"""Acquire deterministic public benchmark splits through Hugging Face's row API."""

import concurrent.futures
import hashlib
import json
import random
import re
import unicodedata
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

from pydantic import BaseModel, Field, model_validator

from benchmarks.pilot import extract_answer

SEED = 42
DATA = Path("data/day2")
MMLU = "cais/mmlu"
GSM = "openai/gsm8k"
PLAN = (
    (MMLU, "all", "dev", 285, "train", 275),
    (MMLU, "all", "validation", 1531, "validation", 75),
    (MMLU, "all", "test", 14042, "test", 75),
    (GSM, "main", "train", 7473, "train", 425),
    (GSM, "main", "train", 7473, "validation", 75),
    (GSM, "main", "test", 1319, "test", 75),
)


def normalized(text):
    return " ".join(re.findall(r"\w+", unicodedata.normalize("NFKC", text).casefold()))


class Question(BaseModel):
    id: str
    dataset: str
    revision: str = Field(pattern=r"^[0-9a-f]{40}$")
    config: str
    original_split: str
    split: str
    row_index: int = Field(ge=0)
    question: str = Field(min_length=1)
    options: list[str] | None = None
    subject: str
    answer: str

    @model_validator(mode="after")
    def check_source(self):
        allowed = {
            (dataset, config, original, split)
            for dataset, config, original, _, split, _ in PLAN
        }
        if (self.dataset, self.config, self.original_split, self.split) not in allowed:
            raise ValueError("Invalid source and project split combination")
        if not normalized(self.question):
            raise ValueError("Empty normalized question")
        if self.dataset == MMLU:
            if not self.options or len(self.options) != 4 or self.answer not in tuple("ABCD"):
                raise ValueError("Invalid MMLU choices or answer")
        elif self.options is not None or extract_answer(GSM, self.answer) is None:
            raise ValueError("Invalid GSM8K answer")
        return self


def validate_unique(questions):
    ids, texts = set(), set()
    for item in questions:
        key = normalized(item.question)
        if item.id in ids or key in texts:
            raise ValueError(f"Duplicate question: {item.id}")
        ids.add(item.id)
        texts.add(key)


def question_text(item):
    if item.options:
        choices = "\n".join(f"{letter}. {choice}" for letter, choice in zip("ABCD", item.options))
        return f"{item.question}\n{choices}"
    return item.question


def prompt_for(item):
    instruction = ("Choose the correct option. Reply with the letter A, B, C, or D."
                   if item.options else "Solve the problem. End your response with a line in the format #### <number>.")
    return f"{instruction}\n\n{question_text(item)}"


def read_json(url):
    from time import sleep
    from urllib.error import URLError

    for attempt in range(3):
        try:
            with urlopen(url, timeout=45) as response:
                return json.load(response)
        except URLError:
            if attempt == 2:
                raise
            sleep(attempt + 1)


def fetch_block(source, start, count):
    dataset, config, split = source
    query = urlencode(dict(dataset=dataset, config=config, split=split, offset=start, length=count))
    return read_json(f"https://datasets-server.huggingface.co/rows?{query}")["rows"]


def acquire():
    rng = random.Random(SEED)
    datasets = {source[0] for source in PLAN}
    metadata = {name: read_json(f"https://huggingface.co/api/datasets/{name}") for name in sorted(datasets)}
    revisions = {name: value["sha"] for name, value in metadata.items()}
    licenses = {name: value["cardData"]["license"] for name, value in metadata.items()}
    if any(value not in ("mit", ["mit"]) for value in licenses.values()):
        raise ValueError("Unexpected dataset licensing metadata")
    licenses = dict.fromkeys(licenses, "mit")
    tasks = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        for dataset, config, original, size, _, target in PLAN:
            source = dataset, config, original
            if source in tasks:
                continue
            # Small blocks spread across each official split, with room for deduplication.
            blocks = list(range(0, size, 25))
            starts = sorted(rng.sample(blocks, min(len(blocks), max(14, (target * 2 + 24) // 25))))
            tasks[source] = [pool.submit(fetch_block, source, start, min(25, size - start)) for start in starts]
        rows = {source: [row for future in futures for row in future.result()] for source, futures in tasks.items()}
    for name, revision in revisions.items():
        if read_json(f"https://huggingface.co/api/datasets/{name}")["sha"] != revision:
            raise RuntimeError("Dataset revision changed during acquisition")
    pilot = json.loads(Path("data/pilot-sample.json").read_text(encoding="utf-8"))
    pilot_texts = {normalized(item["original"]["question"]) for item in pilot}
    used = set(pilot_texts)
    selected = []
    summary = []
    for dataset, config, original, _, split, count in PLAN:
        candidates = rows[dataset, config, original][:]
        rng.shuffle(candidates)
        added = 0
        for item in candidates:
            row = item["row"]
            key = normalized(row["question"])
            if key in used:
                continue
            index = item["row_idx"]
            revision = revisions[dataset]
            identifier = f"{dataset}/{revision}/{config}/{original}/{index}"
            selected.append(Question(
                id=hashlib.sha256(identifier.encode()).hexdigest()[:24],
                dataset=dataset, revision=revision, config=config, original_split=original, split=split,
                row_index=index, question=row["question"], options=row.get("choices"),
                subject=row.get("subject", "grade_school_math"),
                answer="ABCD"[row["answer"]] if dataset == MMLU else row["answer"],
            ))
            used.add(key)
            added += 1
            if added == count:
                break
        if added != count:
            raise RuntimeError(f"Insufficient unique rows from {dataset}/{original}: {added}/{count}")
        summary.append(dict(dataset=dataset, config=config, original_split=original, split=split, count=added))
    validate_unique(selected)
    rng.shuffle(selected)
    DATA.mkdir(parents=True, exist_ok=True)
    lines = "".join(item.model_dump_json() + "\n" for item in selected)
    (DATA / "questions.jsonl").write_text(lines, encoding="utf-8", newline="\n")
    manifest = dict(seed=SEED, revisions=revisions, licenses=licenses, counts=summary,
                    pilot_questions_excluded=len(pilot_texts), unique_questions=len(selected),
                    mmlu_subjects=len({item.subject for item in selected if item.dataset == MMLU}),
                    sha256=hashlib.sha256(lines.encode()).hexdigest(),
                    provenance="Dataset Viewer row indices; repository heads checked before and after fetch")
    (DATA / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(manifest, indent=2))


def read_questions(splits=None):
    records = (json.loads(line) for line in (DATA / "questions.jsonl").read_text(encoding="utf-8").splitlines())
    questions = [Question.model_validate(record) for record in records if splits is None or record["split"] in splits]
    validate_unique(questions)
    return questions


if __name__ == "__main__":
    acquire()
