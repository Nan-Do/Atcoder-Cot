import json
import sqlite3
from tqdm import tqdm

from datasets import Dataset


def main() -> None:
    dbase = sqlite3.connect("./prompts-243.db")
    conversations = []
    total = 0
    for conversation in tqdm(
        dbase.execute(
            "SELECT conversation FROM conversations WHERE conversation IS NOT NULL;"
        ).fetchall()
    ):
        json_obj = json.loads(conversation[0])
        del json_obj["model"]
        if len(json_obj.keys()) > 1:
            total += 1
            continue
        json_obj["messages"] = json.dumps(json_obj["conversation"])
        del json_obj["conversation"]
        conversations.append(json_obj)
    dbase.close()
    print(total)

    ds = Dataset.from_list(conversations)
    ds.push_to_hub("Nan-Do/Atcoder_Debug_Cot")


if __name__ == "__main__":
    main()
