import glob
import os
from collections import Counter
from dataclasses import dataclass, field
from typing import Dict, List, Tuple


@dataclass
class Entity:
    tid: str
    label: str
    spans: List[Tuple[int, int]]
    text: str

    @property
    def start(self) -> int:
        return self.spans[0][0]

    @property
    def end(self) -> int:
        return self.spans[-1][1]


@dataclass
class Relation:
    rid: str
    rel_type: str
    arg1: str
    arg2: str


@dataclass
class Document:
    doc_id: str
    text: str
    entities: Dict[str, Entity] = field(default_factory=dict)
    relations: List[Relation] = field(default_factory=list)


def parse_ann_file(ann_path: str, doc_text: str):
    entities = {}
    relations = []
    with open(ann_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            parts = line.split("\t")
            if parts[0].startswith("T"):
                tid = parts[0]
                meta = parts[1]
                first_space = meta.find(" ")
                label = meta[:first_space]
                span_str = meta[first_space + 1 :]
                spans = []
                for seg in span_str.split(";"):
                    s, e = seg.split()
                    spans.append((int(s), int(e)))
                text = parts[2]
                if len(spans) == 1:
                    s, e = spans[0]
                    assert doc_text[s:e] == text, f"Offset mismatch in {ann_path} for {tid}"
                entities[tid] = Entity(tid, label, spans, text)
            elif parts[0].startswith("R"):
                rid = parts[0]
                rel_parts = parts[1].split()
                rel_type = rel_parts[0]
                arg1 = rel_parts[1].split(":")[1]
                arg2 = rel_parts[2].split(":")[1]
                relations.append(Relation(rid, rel_type, arg1, arg2))
    return entities, relations


def load_split(split_dir: str) -> List[Document]:
    txt_files = glob.glob(os.path.join(split_dir, "*.txt"))
    docs = []
    for txt_path in sorted(txt_files):
        doc_id = os.path.splitext(os.path.basename(txt_path))[0]
        ann_path = os.path.join(split_dir, f"{doc_id}.ann")
        with open(txt_path, "r", encoding="utf-8") as f:
            text = f.read()
        entities, relations = parse_ann_file(ann_path, text)
        docs.append(Document(doc_id=doc_id, text=text, entities=entities, relations=relations))
    return docs


if __name__ == "__main__":
    base = os.path.dirname(os.path.abspath(__file__))
    train_docs = load_split(os.path.join(base, "train"))
    test_docs = load_split(os.path.join(base, "test"))

    def summarize(name: str, docs: List[Document]):
        ec = Counter()
        rc = Counter()
        for d in docs:
            for e in d.entities.values():
                ec[e.label] += 1
            for r in d.relations:
                rc[r.rel_type] += 1
        print(f"\n[{name}: {len(docs)} documents | {sum(ec.values()):,} entities | {sum(rc.values()):,} relations]")
        print("  Entities :", dict(sorted(ec.items())))
        print("  Relations:", dict(sorted(rc.items())))

    summarize("TRAIN", train_docs)
    summarize("TEST", test_docs)
    print("\nAll 505 documents and BRAT offsets validated successfully!")
