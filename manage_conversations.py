import argparse
import json
import sqlite3

from operator import itemgetter
from random import shuffle
from typing import List, Tuple


def get_conversations(con: sqlite3.Connection) -> List[Tuple[int, str, int, str, str]]:
    return con.execute(
        "SELECT wa_submission_id, wa_code, ac_submission_id, ac_code, conversation FROM conversations WHERE conversation IS NOT NULL"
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


def main():
    parser = argparse.ArgumentParser(description="Tool to manage the converations")

    parser.add_argument(
        "-d",
        "--database",
        metavar="database",
        help="File containing the conversations in jsonl format",
        required=True,
        type=str,
    )

    parser.add_argument(
        "-n",
        "--number",
        metavar="conversations_file",
        help="Specify the number of conversations to show (all by default)",
        default=0,
        type=int,
    )

    parser.add_argument(
        "-r",
        "--randomize",
        help="Randomize the conversations before showing them",
        action="store_true",
    )

    args = parser.parse_args()
    prompt_dbase = sqlite3.connect(args.database)

    conversations = list(map(itemgetter(1, 3, 4), get_conversations(prompt_dbase)))
    if args.randomize:
        shuffle(conversations)
    if args.number:
        conversations = conversations[: args.number]

    for wa_code, ac_code, conversation in conversations:
        conversation = json.loads(conversation)
        print(f"MODEL: {conversation['model']}")
        print(f"WA CODE:\n{wa_code}")
        print(f"AC CODE:\n{ac_code}")
        print("=================================")
        print(generate_conversation(conversation))


if __name__ == "__main__":
    main()
