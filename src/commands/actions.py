
"""
This is where the link between identifying the command and executing the action occurs.
"""

import logging
import subprocess
import urllib.parse
import webbrowser

from database.db import *
from database.methods import DbMethods, TaskState
from src.audio.speech import *
from src.commands.apis import *
from src.commands.errors.err_actions import *
from src.utils.state import state
from src.utils.timing import *

logger = logging.getLogger(__name__)


def format_task_rows(rows: list[tuple[object, object, object, object, object]]) -> str:
    if not rows:
        return "No tasks found."

    entries: list[str] = []
    for task_id, name, deadline, status, description in rows:
        entries.append(
            f"Task #{task_id}\n{name}\n• Status: {status or 'pending'}\n• Deadline: {deadline or 'No deadline'}\n{description or 'No description'}"
        )
    return "\n\n".join(entries)


def publish_task_results(rows: list[tuple[object, object, object, object, object]], empty_title: str) -> None:
    if not rows:
        state.show_panel(empty_title, "No tasks found.", category="Tasks")
        return

    for row in rows:
        task_id, name, *_ = row
        state.show_panel(
            f"Task #{task_id}: {name}",
            format_task_rows([row]),
            category="Tasks",
        )


def format_history_rows(rows: list[tuple[object, object, object]]) -> str:
    if not rows:
        return "No command history found."

    return "\n\n".join(
        f"Entry #{history_id}\n• Command: {intent}\n• Target: {target or 'No target'}"
        for history_id, intent, target in rows
    )


def publish_history_results(rows: list[tuple[object, object, object]]) -> None:
    if not rows:
        state.show_panel(
            "Command history",
            "No command history found.",
            category="Command history",
        )
        return

    for row in rows:
        history_id, intent, _ = row
        state.show_panel(
            f"History #{history_id}: {intent}",
            format_history_rows([row]),
            category="Command history",
        )


class Actions:
    def __init__(self):
        self.db_m = DbMethods()
        create_table()
        self.router = {
            "VIEW_TASKS": self.view_tasks,
            "ADD_TASK": self.add_task,
            "VIEW_HISTORY": self.view_history,
            "OPEN_APP": self.open_app,
            "CLOSE_APP": self.close_app,
            "SEARCH": self.search,
            "ASK_GEMINI": self.ask_gemini,
            "PLAY_MUSIC": self.play_music,
            "UPDATE": self.update,
            "NEXT_MUSIC": self.next_music,
            "UP_VOL": self.up_vol,
            "DOWN_VOL": self.down_vol,
            "STOP_MUSIC": self.stop_music,
            "RESUME_MUSIC": self.resume_music,
            "DELETE_TASK": self.delete_task,
            "VIEW_SINGLE_TASK": self.view_unic_task,
            "UPDATE_TASK": self.update_task
        }

        
    def process(self, intent:str):
        if intent in self.router:
            action = self.router[intent]
            action(intent)

    def update_task(self, intent: str):
        task_name = ask_user("What is the name of the task you want to update?")
        
        if verify_task(task_name):
            new_name = None

            #update name
            while True:
                new_name = ask_user("Say the new task name")

                with measure("Update task name"):
                    if new_name == "skip":
                        new_name = task_name
                        break
                    if verify_task(new_name):
                        speech("Task already exists")
                        continue
                        
                    update_task_name(task_name, new_name) #old name, new name
                    break

            #update datetime
            while True:
                new_date = ask_user("Say the new task date")

                with measure("Update task date"):
                    if new_date == "skip":
                        break
    
                    formated_t = self.db_m.formatDate(new_date)
    
                    if formated_t is not None:
                        update_task_time(new_name, formated_t)
                        break
                    else:
                        speech("The new datetime is invalid")

            #update status
            while True:
                status = ask_user("Say the new task status")

                with measure("Update task status"):
                    if status == "skip":
                        status = TaskState.PENDING.value
                        break
    
                    try:
                        status = TaskState(status).value
                        update_task_status(new_name, status)
                        break
                    
                    except ValueError:
                        error = StatusError()
                        logger.error("[%s] %s", error.code, error.user_message)
                        speech(error.user_message)
                        continue

            #update description
            while True:
                description = ask_user("Say the new description")

                with measure("Update task description"):
                    if description == "skip":
                        break
    
                    update_task_description(new_name, description)
                    break

            speech("Task has been updated")
            state.set_status("Task updated!")
            history_insert(intent, new_name)
            
        else:
            error = TaskNotFoundError()
            logger.warning("[%s] %s", error.code, error.user_message)
            speech(error.user_message)
            return
                
    def view_unic_task(self, intent: str):
        task_name = ask_user("What is the name of the task you want to see?")

        try:
            result = view_single_task(task_name)

            if result:
                for row in result:
                    print(row)

            publish_task_results(result or [], f"Task: {task_name}")
            state.set_status("Task loaded")
            history_insert(intent, task_name)
            
        except TaskNotFoundError as error:
            logger.error("[%s] %s", error.code, error.user_message)
            speech(error.user_message)
            return
       

    def delete_task(self, intent: str):
        task_name = ask_user("What is the name of the task you want to delete?")
        result = delete_task(task_name)

        if not result: 
            speech(f"Task {task_name} not found.")
            return

        speech(f"Task{task_name} has been deleted.")
        history_insert(intent, task_name)
        
    def view_tasks(self, intent: str):
        target = "all tasks"

        try:
            result = view_tasks()
            if result:
                for row in result:
                    print(row)

            publish_task_results(result or [], "Tasks")
            state.set_status("Tasks loaded")
            history_insert(intent, target)
                        
        except TaskNotFoundError as error:
            logger.error("[%s] %s", error.code, error.user_message)
            speech(error.user_message)
            return

    def add_task(self, intent: str):
        name = None
        formated_t = None
        description = None
        status = None

        while True:
            name = ask_user("What is the name of the task?")

            with measure("Add task name"):
                
                if not verify_task(name):
                    break
                else:
                    speech(f"A task with the name {name} already exists. Please choose a different name.")
                            
        while True:
            time_remaining = ask_user("What is the time remaining for the task?")

            with measure("Add task date"):
                if time_remaining == "skip":
                    formated_t = None
                    break
    
                formated_t = self.db_m.formatDate(time_remaining)
    
                if formated_t is not None:
                    break
                    
        while True:
            status = ask_user("What is the status of the task?")

            with measure("Add task status"):
                if status == "skip":
                    status = None
                    break
                try:
                    # pending, finished, in progress
                    status = TaskState(status).value
                    break
                    
                except ValueError:
                    error = StatusError()
                    logger.error("[%s] %s", error.code, error.user_message)
                    speech(error.user_message)
                    continue
                
        description = ask_user("What is the description of the task?")

        with measure("Add task description"):
            if description == "skip":
                description = None
            
        create_task(name, formated_t, status, description)
        speech(f"Task {name} created.")
        state.set_status("Task created!")
        history_insert(intent, name)

    def view_history(self, intent: str):
        target = "view history"

        try:
            result = history_query()

            if result:
                for row in result:
                    print(row)

            publish_history_results(result or [])
            state.set_status("History loaded")

        except HistoryQueryError as error:
            logger.error("[%s] %s", error.code, error.user_message)
            speech(error.user_message)
            return
                
        history_insert(intent, target)

    def search(self, intent: str):
        target = ask_user("What would you like to search for?")
        formatted_content = urllib.parse.quote(target)
        url = f"https://www.google.com/search?q={formatted_content}"

        try:
            if not webbrowser.open(url):
                raise UrlError()
        except (OSError, UrlError):
            error = UrlError()
            logger.exception("[%s] %s", error.code, error.user_message)
            speech(error.user_message)
            return

        speech(f"Searching for {target}.")
        history_insert(intent, target)

    def open_app(self, intent: str):
        target = ask_user("Which application would you like to open?")
        try:
            _ = subprocess.Popen([target])
        except OSError:
            error = AppNotFound()
            logger.exception("[%s] %s", error.code, error.user_message)
            speech(f"{target} {error.user_message}")
            return

        speech(f"Opened {target}.")
        history_insert(intent, target)

    def close_app(self, intent: str):
        target = ask_user("Which application would you like to close?")
        try:
            _ = subprocess.Popen(["kill", target])
        except OSError:
            error = AppNotFound()
            logger.exception("[%s] %s", error.code, error.user_message)
            speech(f"{target} {error.user_message}")
            return

        speech(f"Closed {target}.")
        history_insert(intent, target)
        
    def ask_gemini(self, intent: str):
        target = ask_user("hello, how can i help you?")

        with measure("Ask Gemini"):
            speech("Thinking")

            response = ask_gemini(target) or "Gemini did not return a response."
            print(response)
            state.show_panel("Gemini", response, category="Gemini")
            state.set_status("Gemini response ready")

        history_insert(intent, target)

    def play_music(self, intent: str):
        

        target = ask_user("What would you like to hear?")
        #Captures the "play music-name" command and searches for the specific song on Spotify
        #You need Spotify for Developers and spotify-launcher.
        try:
            sp = get_client()
            _ = subprocess.Popen(["spotify-launcher"])
            
            if target:
                result = sp.search(q=target, limit= 1, type="track")

                if result:
                    tracks = result.get("tracks", {}).get("items", [])
    
                    if tracks:
                        music_uri = tracks[0]["uri"] #select the first track and your uri
                        sp.start_playback(uris = [music_uri])
                        speech(f"Playing {target}.")
                        history_insert(intent, target)

                    else:
                        speech("Music not found!")

        except OSError:
            error = SpotifyError()
            logger.exception("[%s] %s", error.code, error.user_message)
            speech("Spotify is not installed or not found. Please install Spotify and try again.")
            return
            
        except Exception:
            error = SpotifyError()
            logger.exception("[%s] %s", error.code, error.user_message)
            speech(error.user_message)
            return

    def update(self, intent: str):
        _ = subprocess.Popen(["sudo", "pacman", "-Syu"])
        speech("Update started.")
        history_insert(intent)

    def next_music(self, intent: str):
        _ = subprocess.Popen(["playerctl", "next"])
        history_insert(intent)

    def up_vol(self, intent: str):
        _ =subprocess.Popen(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", "5%+"])
        history_insert(intent)

    def down_vol(self, intent: str):
        _ = subprocess.Popen(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", "5%-"])
        history_insert(intent)

    def stop_music(self, intent: str):
        _ = subprocess.Popen(["playerctl", "stop"])
        history_insert(intent)

    def resume_music(self, intent: str):
        _ = subprocess.Popen(["playerctl", "play"])
        history_insert(intent)

    