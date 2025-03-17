#!/usr/bin/env python3

import argparse
import concurrent.futures
import json
import logging
import os
import sqlite3
import time

from collections import deque
from google import genai
from json_repair import repair_json
from random import shuffle
from tqdm import tqdm
from typing import List, Tuple, Union

MODEL_THINKING = "gemini-2.0-flash-thinking-exp"
MODEL_NORMAL = "gemini-2.0-flash"
MODEL = MODEL_THINKING
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")

# create logger with 'Leetcode_scrapper'
log = logging.getLogger("Conversation generator")
log.setLevel(logging.DEBUG)

# create formatter and add it to the handlers
formatter = logging.Formatter("%(asctime)s - %(levelname)s - %(message)s")

info_handler = logging.StreamHandler()
info_handler.setLevel(logging.INFO)
info_handler.setFormatter(formatter)
log.addHandler(info_handler)


def get_prompt_data(
    con: sqlite3.Connection,
) -> List[Tuple[int, int, str, str, str, str]]:
    return con.execute(
        "SELECT wa_submission_id, ac_submission_id, statement, wa_code, ac_code, diff FROM conversations WHERE conversation IS NULL"
    ).fetchall()


def get_conversation(client: genai.Client, prompt: str, model: str) -> Union[None, str]:
    try:
        response = client.models.generate_content(model=model, contents=prompt)
    except genai.errors.ServerError:
        return None
    except genai.errors.ClientError as error:
        log.error(f"Client Error detected waiting for 1m.\nError message: {error}")
        time.sleep(60)
        return None

    return response.text if (response and response.text) else None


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
        "-l",
        "--parallel_requests",
        metavar="parallel_requests",
        help="Specify the number of parallel requests to make to Google (5 by default).",
        default=5,
        type=int,
    )

    parser.add_argument(
        "-s",
        "--show_to_stdout",
        help="The tool will print to the stdout the spcefied number of prompts instead of using a model to generate the converesations.",
        action="store_true",
    )

    parser.add_argument(
        "-o",
        "--use_normal",
        help="By default the model will use the thinking model using this flag will force of the normal model that has higher quotas.",
        action="store_true",
    )

    parser.add_argument(
        "-n",
        "--num_conversations",
        metavar="conversations_to_generate",
        help="The number of conversations to generate",
        default=0,
        type=int,
    )

    args = parser.parse_args()
    prompt_dbase = sqlite3.connect(args.database)
    prompt_base = open(args.prompt).read()
    prompts_queue = get_prompt_data(prompt_dbase)
    shuffle(prompts_queue)
    if args.num_conversations:
        prompts_queue = prompts_queue[: args.num_conversations]
    prompts_queue = deque(prompts_queue)

    if args.show_to_stdout:
        for wa_id, ac_id, statement, wa_code, ac_code, diff in prompts_queue:
            prompt = prompt_base.format(statement, wa_code, ac_code, diff)
            print(prompt)
            print("================================================")
        return

    model = MODEL_THINKING
    if args.use_normal:
        model = MODEL_NORMAL

    if model == MODEL_THINKING:
        log.info("Using the thinking model")
    else:
        log.info("Using the normal model")

    clients = []
    for _ in range(args.parallel_requests):
        if model == MODEL_THINKING:
            client = genai.Client(
                api_key=GOOGLE_API_KEY, http_options={"api_version": "v1alpha"}
            )
        else:
            client = genai.Client(api_key=GOOGLE_API_KEY)

        clients.append(client)

    pbar = tqdm(total=len(prompts_queue))
    while prompts_queue:
        prompts, data = [], []
        while len(prompts) < args.parallel_requests and prompts_queue:
            wa_id, ac_id, statement, wa_code, ac_code, diff = prompts_queue.popleft()
            prompts.append(prompt_base.format(statement, wa_code, ac_code, diff))
            data.append((wa_id, ac_id, statement, wa_code, ac_code, diff))

        finished = 0
        start = time.time()
        with concurrent.futures.ThreadPoolExecutor(
            max_workers=len(prompts)
        ) as executor:
            results = list(
                executor.map(
                    get_conversation,
                    clients,
                    prompts,
                    [model] * len(prompts),
                    timeout=300,
                )
            )

        for conversation, prompt_data in zip(results, data):
            wa_id, ac_id, statement, wa_code, ac_code, diff = prompt_data
            if not conversation:
                prompts_queue.append(prompt_data)
            else:
                try:
                    json_conversation_object = json.loads(
                        repair_json("\n".join(conversation.split("\n")[1:-1]))
                    )
                    json_conversation_object["model"] = model
                    prompt_dbase.execute(
                        "UPDATE conversations SET conversation = ? WHERE wa_submission_id = ? AND ac_submission_id = ?",
                        (json.dumps(json_conversation_object), wa_id, ac_id),
                    )
                    prompt_dbase.commit()
                    finished += 1
                    pbar.update(1)
                except json.decoder.JSONDecodeError:
                    # prompts_queue.append(prompt_data)
                    log.error(
                        f"Error trying to decode the following conversation from: {wa_id}-{ac_id}"
                    )
                except TypeError:
                    # prompts_queue.append(prompt_data)
                    log.error(
                        f"Error trying to decode the following conversation from: {wa_id}-{ac_id}"
                    )

        end = time.time()
        waiting_time = max(0, 60 - (end - start) + 5)
        log.info(
            f"It took {end - start:.2f}s to get the responses. Waiting for {waiting_time:.2f}s"
        )
        time.sleep(waiting_time)
    pbar.close()


if __name__ == "__main__":
    main()
