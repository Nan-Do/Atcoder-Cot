import argparse
import json
import sqlite3

from tqdm import tqdm
from typing import List, Tuple, Set, Iterable


def get_conversations(
    con: sqlite3.Connection,
) -> List[Tuple[int, str, int, str, str, str]]:
    return con.execute(
        "SELECT wa_submission_id, wa_code, ac_submission_id, ac_code, statement, conversation FROM conversations WHERE conversation IS NOT NULL"
    ).fetchall()


def generate_conversation(json_object) -> str:
    strings = []
    for turn in json_object["conversation"]:
        if turn["role"] == "user":
            strings.append((f"[User]:\n{turn['content']}"))
        else:
            if "reasoning" in turn:
                strings.append(
                    f"[System]:\n<think>\n{turn['reasoning']}\n<\\think>\n{turn['content']}"
                )
            else:
                strings.append(f"[System]:\n<think><\\think>\n{turn['content']}")

    return "\n\n".join(strings)


def process_text(text: str) -> Iterable[str]:
    return filter(lambda x: x, map(lambda x: x.strip(), text.split("\n")))


def missing_lines(l1: List[str], l2: Set[str]) -> List[str]:
    return [line for line in l1 if line not in l2]


def main():
    parser = argparse.ArgumentParser(
        description="Tool to check the integrity of  the converations"
    )

    parser.add_argument(
        "-d",
        "--database",
        metavar="database",
        help="File containing the conversations in json format",
        required=True,
        type=str,
    )

    parser.add_argument(
        "-r",
        "--remove",
        help="Remove the conversations that have a problem",
        action="store_true",
    )

    args = parser.parse_args()
    prompt_dbase = sqlite3.connect(args.database)
    total, has_diff, no_statement, no_ac_code, no_wa_code, bad_formed = 0, 0, 0, 0, 0, 0
    for wa_id, wa_code, ac_id, ac_code, statement, conversation in tqdm(
        get_conversations(prompt_dbase)
    ):
        to_remove = False
        try:
            conv = generate_conversation(json.loads(conversation))
            statement_lines = list(process_text(statement))
            conv_lines = set(process_text(conv))
            wa_code_lines = list(process_text(wa_code))
            ac_code_lines = list(process_text(ac_code))
            if " diff " in conv:
                has_diff += 1
                to_remove = True
            elif len(missing_lines(statement_lines, conv_lines)):
                no_statement += 1
                to_remove = True
            elif len(missing_lines(wa_code_lines, conv_lines)):
                no_wa_code += 1
                to_remove = True
            elif len(missing_lines(ac_code_lines, conv_lines)):
                no_ac_code += 1
                to_remove = True
            else:
                total += 1
        except (TypeError, KeyError):
            bad_formed += 1
            to_remove = True

        if args.remove and to_remove:
            prompt_dbase.execute(
                "UPDATE conversations SET conversation = NULL WHERE wa_submission_id = ? AND ac_submission_id = ?",
                (wa_id, ac_id),
            )

    if args.remove:
        prompt_dbase.commit()

    print(
        f"\nREPORT:\n=======\n  Valid: {total}\n  Has Diff: {has_diff}\n  Bad Formed: {bad_formed}\n  No Statement: {no_statement}\n  "
        + f"No AC Code: {no_ac_code}\n  No Wa Code: {no_wa_code}"
    )


if __name__ == "__main__":
    main()
