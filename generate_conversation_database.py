import argparse
import difflib
import os
import sqlite3
import subprocess

from tempfile import TemporaryDirectory
from typing import Dict, List, Tuple
from tqdm import tqdm


def initialize_database(dbase_name: str) -> sqlite3.Connection:
    con = sqlite3.connect(dbase_name)

    # Create conversation Table
    con.execute(
        """CREATE TABLE conversations(
            wa_submission_id INTEGER,
            ac_submission_id INTEGER,
            contest_number INTEGER,
            letter TEXT,
            username TEXT,
            language TEXT,
            statement TEXT,
            wa_code TEXT,
            ac_code TEXT,
            diff TEXT,
            conversation TEXT,
            PRIMARY KEY(wa_submission_id, ac_submission_id)
        );"""
    )

    con.commit()
    return con


def connect_to_database(dbase_name: str) -> sqlite3.Connection:
    if not os.path.exists(dbase_name):
        print(f"The database {dbase_name} doesn't exist, creating it.")
        con = initialize_database(dbase_name)
    else:
        con = sqlite3.connect(dbase_name)
    return con


def get_submissions(
    con: sqlite3.Connection,
) -> List[Tuple[str, int, str, str, str, int, str, int]]:
    submissions_query = """
        SELECT DISTINCT s1.username, s1.contest_number, s1.letter, s1.language, s1.code, s1.submission_id, s2.code, s2.submission_id
        FROM submission s1
        LEFT JOIN submission s2
        ON s1.username = s2.username AND s1.letter = s2.letter AND s1.language = s2.language AND s1.contest_number = s2.contest_number
        WHERE s1.status = 'WA' and s2.status = 'AC' AND s2.date > s1.date;
    """
    return con.execute(submissions_query).fetchall()


def get_tasks(con: sqlite3.Connection) -> Dict[str, str]:
    tasks_query = "SELECT letter, problem_statement FROM task"
    task_statements = {}
    for letter, statement in con.execute(tasks_query).fetchall():
        task_statements[letter] = statement
    return task_statements


def save_code_to_file(path: str, code: str) -> None:
    with open(path, "w") as f:
        f.write(code)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Tool to generate the database containing the information to generate the prompt to generate the conversational dataset"
    )

    parser.add_argument(
        "-s",
        "--source",
        metavar="source_database_name",
        help="Sqlite3 file that contains the database with the atcoder submissions",
        required=True,
        type=str,
    )

    parser.add_argument(
        "-d",
        "--dest",
        metavar="dest_database_name",
        help="Sqlite3 file that contains the prompt database, it will be created if it doesn't exist (atcoder.db by default).",
        required=True,
        type=str,
    )

    parser.add_argument(
        "-p",
        "--pydiff",
        help="Use the python difflib library instead of the diff tool to compute the differences between the wrong and accepted submissions",
        action="store_true",
    )

    args = parser.parse_args()
    atcoder_dbase = sqlite3.connect(args.source)
    prompt_dbase = connect_to_database(args.dest)
    task_statements = get_tasks(atcoder_dbase)
    tmp_dir_path = TemporaryDirectory()

    for (
        username,
        contest_number,
        letter,
        language,
        wa_code,
        wa_id,
        ac_code,
        ac_id,
    ) in tqdm(get_submissions(atcoder_dbase)):
        if args.pydiff:
            diff = "".join(
                difflib.ndiff(
                    wa_code.splitlines(keepends=True),
                    ac_code.splitlines(keepends=True),
                )
            )
        else:
            wa_snippet_path = f"{tmp_dir_path.name}/wa_snippet"
            save_code_to_file(wa_snippet_path, wa_code)
            ac_snippet_path = f"{tmp_dir_path.name}/ac_snippet"
            save_code_to_file(ac_snippet_path, ac_code)
            diff = subprocess.run(
                ["diff", "-y", wa_snippet_path, ac_snippet_path],
                capture_output=True,
                text=True,
            ).stdout

        prompt_dbase.execute(
            "INSERT INTO conversations VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                wa_id,
                ac_id,
                contest_number,
                letter,
                username,
                language,
                task_statements[letter],
                wa_code,
                ac_code,
                diff,
                None,
            ),
        )
    prompt_dbase.commit()
    tmp_dir_path.cleanup()


if __name__ == "__main__":
    main()
