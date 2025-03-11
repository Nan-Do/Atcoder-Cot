#!/usr/bin/env python3

import argparse
import json
import sqlite3
import os
import tempfile

from google import genai
from json_repair import repair_json
from tqdm import tqdm
from random import shuffle

MODEL = "gemini-2.0-flash-thinking-exp"
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")


def get_prompt_data(con: sqlite3.Connection):
    return con.execute(
        "SELECT wa_submission_id, ac_submission_id, statement, wa_code, ac_code, diff FROM conversations WHERE conversation IS NULL"
    ).fetchall()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Tool to generate the database containing the information to generate the prompt to generate the conversational dataset"
    )

    parser.add_argument(
        "-d",
        "--database",
        metavar="database_name",
        help="Sqlite3 file that contains the database with the prompt data",
        required=True,
        type=str,
    )

    parser.add_argument(
        "-p",
        "--prompt",
        metavar="prompt",
        help="File containing the text prompt to generate the conversations",
        required=True,
        type=str,
    )

    parser.add_argument(
        "-g",
        "--generate_random_prompt",
        metavar="prompt",
        help="The tool will print to the stdout the spcefied number of prompts instead of using a model to generate the converesations.",
        default=0,
        type=int,
    )

    args = parser.parse_args()
    prompt_dbase = sqlite3.connect(args.database)
    prompt_base = open(args.prompt).read()
    prompt_data = get_prompt_data(prompt_dbase)
    shuffle(prompt_data)

    if args.generate_random_prompt > 0:
        for idx in range(args.generate_random_prompt):
            wa_id, ac_id, statement, wa_code, ac_code, diff = prompt_data[idx]
            prompt = prompt_base.format(statement, wa_code, ac_code, diff)
            print(prompt)
            print("================================================")
        return

    total_conversations = 0
    client = genai.Client(api_key=GOOGLE_API_KEY)
    for wa_id, ac_id, statement, wa_code, ac_code, diff in tqdm(prompt_data):
        if total_conversations > 1450:
            break

        prompt = prompt_base.format(statement, wa_code, ac_code, diff)
        response = client.models.generate_content(model=MODEL, contents=prompt)
        if not response or not response.text:
            print(f"{wa_id} {ac_id} produced an invalid response text {response}")
            continue
        try:
            json_conversation_object = json.loads(
                repair_json("\n".join(response.text.split("\n")[1:-1]))
            )
            json_conversation_object["model"] = MODEL
            prompt_dbase.execute(
                "UPDATE conversations SET conversation = ? WHERE wa_submission_id = ? AND ac_submission_id = ?",
                (json.dumps(json_conversation_object), wa_id, ac_id),
            )
            prompt_dbase.commit()
        except json.decoder.JSONDecodeError:
            print(
                f"Error trying to decode the following conversation from: {wa_id}-{ac_id}"
            )
        except TypeError:
            print(
                f"Error trying to decode the following conversation from: {wa_id}-{ac_id}"
            )
            print(f"Response:\n{response.text}")
        total_conversations += 1


if __name__ == "__main__":
    main()
