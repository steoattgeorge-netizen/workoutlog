"""Touch-friendly workout log. Run with: python main.py"""

from datetime import date

import os

from kivy.config import Config
from kivy.utils import platform

if platform not in ("android", "ios"):
    Config.set("graphics", "width", "420")
    Config.set("graphics", "height", "780")
    Config.set("graphics", "resizable", "1")

from kivy.app import App
from kivy.core.window import Window
from kivy.graphics import Color, Rectangle
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.screenmanager import Screen, ScreenManager
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput

import db
import logic

BG = (0.11, 0.12, 0.14, 1)
CARD = (0.18, 0.20, 0.23, 1)
FIELD = (0.23, 0.25, 0.29, 1)
TEXT = (0.96, 0.95, 0.93, 1)
MUTED = (0.68, 0.70, 0.73, 1)
AMBER = (0.93, 0.55, 0.16, 1)
GREEN = (0.28, 0.62, 0.42, 1)
RED = (0.72, 0.28, 0.26, 1)
BLUE = (0.28, 0.42, 0.58, 1)


def paint(widget, rgba):
    with widget.canvas.before:
        color = Color(*rgba)
        rect = Rectangle(pos=widget.pos, size=widget.size)

    def sync(*_args):
        rect.pos = widget.pos
        rect.size = widget.size

    widget.bind(pos=sync, size=sync)
    return color, rect


class DarkScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        paint(self, BG)


def label(text, height=28, color=TEXT, font_size="16sp", halign="left", bold=False):
    widget = Label(
        text=text,
        color=color,
        font_size=font_size,
        bold=bold,
        size_hint_y=None,
        height=dp(height),
        halign=halign,
        valign="middle",
    )
    widget.bind(size=lambda instance, _size: setattr(instance, "text_size", (instance.width, None)))
    return widget


def button(text, rgba, on_press, height=52):
    widget = Button(
        text=text,
        size_hint_y=None,
        height=dp(height),
        background_normal="",
        background_color=rgba,
        color=TEXT,
        font_size="17sp",
        bold=True,
    )
    widget.bind(on_press=on_press)
    return widget


def field(hint, **kwargs):
    return TextInput(
        hint_text=hint,
        multiline=False,
        write_tab=False,
        size_hint_y=None,
        height=dp(48),
        font_size="18sp",
        padding=[dp(12), dp(12)],
        background_normal="",
        background_color=FIELD,
        foreground_color=TEXT,
        hint_text_color=MUTED,
        cursor_color=AMBER,
        **kwargs,
    )


class ExerciseEditor(BoxLayout):
    def __init__(self, on_remove, values=None, **kwargs):
        super().__init__(orientation="vertical", size_hint_y=None, height=dp(118), spacing=dp(4), padding=[dp(8), dp(8)], **kwargs)
        paint(self, CARD)
        values = values or {}
        top = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(6))
        self.name = field("Exercise", text=str(values.get("name", "")))
        remove = button("X", RED, lambda *_: on_remove(self), height=48)
        remove.size_hint_x = None
        remove.width = dp(48)
        top.add_widget(self.name)
        top.add_widget(remove)
        numbers = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(6))
        self.weight = field("Weight kg", text=_editor_number(values.get("weight", "")), input_filter="float")
        self.sets = field("Sets", text=_editor_number(values.get("sets", "")), input_filter="int")
        self.reps = field("Reps", text=_editor_number(values.get("reps", "")), input_filter="int")
        numbers.add_widget(self.weight)
        numbers.add_widget(self.sets)
        numbers.add_widget(self.reps)
        self.add_widget(top)
        self.add_widget(numbers)

    def values(self):
        return {
            "name": self.name.text,
            "weight": self.weight.text,
            "sets": self.sets.text,
            "reps": self.reps.text,
        }


def _editor_number(value):
    if value == "" or value is None:
        return ""
    if isinstance(value, float):
        return logic.format_weight(value)
    return str(value)


class HomeScreen(DarkScreen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        root = BoxLayout(orientation="vertical", padding=dp(16), spacing=dp(10))
        root.add_widget(label("Workout Log", height=36, font_size="24sp", bold=True))
        root.add_widget(label("Oldest first", height=20, color=MUTED, font_size="13sp"))
        self.notice = label("", height=24, color=GREEN, font_size="15sp")
        root.add_widget(self.notice)
        self.list_box = GridLayout(cols=1, spacing=dp(8), size_hint_y=None)
        self.list_box.bind(minimum_height=self.list_box.setter("height"))
        scroll = ScrollView()
        scroll.add_widget(self.list_box)
        root.add_widget(scroll)
        actions = BoxLayout(size_hint_y=None, height=dp(52), spacing=dp(8))
        actions.add_widget(button("New", AMBER, self.open_new))
        actions.add_widget(button("Search", BLUE, lambda *_: setattr(self.manager, "current", "search")))
        actions.add_widget(button("Compare", GREEN, lambda *_: setattr(self.manager, "current", "compare")))
        root.add_widget(actions)
        self.add_widget(root)

    def set_notice(self, text):
        self.notice.text = text

    def on_pre_enter(self):
        self.refresh()

    def refresh(self):
        self.list_box.clear_widgets()
        workouts = logic.list_workouts()
        if not workouts:
            self.list_box.add_widget(label("No workouts recorded", height=40, color=MUTED))
            return
        for workout in workouts:
            title = workout["title"] or "Workout"
            count = workout["exercise_count"]
            noun = "exercise" if count == 1 else "exercises"
            text = f"{workout['date']}   {title}\n{count} {noun}"
            item = button(text, CARD, lambda *_args, workout_id=workout["workout_id"]: self.open_detail(workout_id), height=72)
            item.halign = "left"
            item.valign = "middle"
            item.padding = [dp(12), dp(8)]
            item.bind(size=lambda instance, _size: setattr(instance, "text_size", (instance.width - dp(24), None)))
            self.list_box.add_widget(item)

    def open_new(self, *_args):
        self.manager.get_screen("form").prepare_new()
        self.manager.current = "form"

    def open_detail(self, workout_id):
        self.manager.get_screen("detail").show(workout_id)
        self.manager.current = "detail"


class FormScreen(DarkScreen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.workout_id = None
        self.rows = []
        root = BoxLayout(orientation="vertical", padding=dp(16), spacing=dp(8))
        self.heading = label("New workout", height=34, font_size="22sp", bold=True)
        root.add_widget(self.heading)
        root.add_widget(label("Date", height=22, color=MUTED, font_size="14sp"))
        self.date_input = field("YYYY-MM-DD")
        root.add_widget(self.date_input)
        root.add_widget(label("Title (optional)", height=22, color=MUTED, font_size="14sp"))
        self.title_input = field("Push, legs, or leave blank")
        root.add_widget(self.title_input)
        self.exercise_box = GridLayout(cols=1, spacing=dp(8), size_hint_y=None)
        self.exercise_box.bind(minimum_height=self.exercise_box.setter("height"))
        scroll = ScrollView()
        scroll.add_widget(self.exercise_box)
        root.add_widget(scroll)
        root.add_widget(button("Add exercise", BLUE, lambda *_: self.add_row(), height=46))
        self.message = label("", height=48, color=RED, font_size="15sp")
        root.add_widget(self.message)
        actions = BoxLayout(size_hint_y=None, height=dp(52), spacing=dp(8))
        actions.add_widget(button("Back", CARD, lambda *_: setattr(self.manager, "current", "home")))
        actions.add_widget(button("Save", AMBER, self.save))
        root.add_widget(actions)
        self.add_widget(root)

    def prepare_new(self):
        self.workout_id = None
        self.heading.text = "New workout"
        self.date_input.text = date.today().isoformat()
        self.title_input.text = ""
        self.message.text = ""
        self.exercise_box.clear_widgets()
        self.rows = []
        self.add_row()

    def prepare_edit(self, workout_id):
        workout = logic.get_workout(workout_id)
        if workout is None:
            self.prepare_new()
            self.message.text = "Workout not found."
            self.message.color = RED
            return
        self.workout_id = workout_id
        self.heading.text = "Edit workout"
        self.date_input.text = workout["date"]
        self.title_input.text = workout["title"]
        self.message.text = ""
        self.exercise_box.clear_widgets()
        self.rows = []
        for exercise in workout["exercises"]:
            self.add_row(exercise)
        if not self.rows:
            self.add_row()

    def add_row(self, values=None):
        row = ExerciseEditor(self.remove_row, values)
        self.rows.append(row)
        self.exercise_box.add_widget(row)

    def remove_row(self, row):
        if row in self.rows:
            self.rows.remove(row)
            self.exercise_box.remove_widget(row)

    def save(self, *_args):
        payload = [row.values() for row in self.rows]
        if self.workout_id is None:
            ok, message, workout_id = logic.save_workout(self.date_input.text, self.title_input.text, payload)
        else:
            ok, message = logic.update_workout(self.workout_id, self.date_input.text, self.title_input.text, payload)
            workout_id = self.workout_id
        self.message.text = message
        self.message.color = GREEN if ok else RED
        if ok:
            detail = self.manager.get_screen("detail")
            detail.show(workout_id)
            detail.message.text = message
            detail.message.color = GREEN
            self.manager.get_screen("home").set_notice(message)
            self.manager.current = "detail"


class DetailScreen(DarkScreen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.workout_id = None
        root = BoxLayout(orientation="vertical", padding=dp(16), spacing=dp(8))
        self.heading = label("Workout", height=34, font_size="22sp", bold=True)
        self.subtitle = label("", height=24, color=MUTED, font_size="15sp")
        root.add_widget(self.heading)
        root.add_widget(self.subtitle)
        self.body = label("", height=40, font_size="17sp")
        self.body.bind(texture_size=self._fit_body)
        holder = GridLayout(cols=1, size_hint_y=None)
        holder.bind(minimum_height=holder.setter("height"))
        holder.add_widget(self.body)
        scroll = ScrollView()
        scroll.add_widget(holder)
        root.add_widget(scroll)
        self.message = label("", height=28, color=GREEN, font_size="15sp")
        root.add_widget(self.message)
        actions = BoxLayout(size_hint_y=None, height=dp(52), spacing=dp(8))
        actions.add_widget(button("Back", CARD, lambda *_: setattr(self.manager, "current", "home")))
        actions.add_widget(button("Edit", BLUE, self.edit))
        actions.add_widget(button("Delete", RED, self.confirm_delete))
        root.add_widget(actions)
        self.add_widget(root)

    def _fit_body(self, instance, size):
        instance.height = max(dp(40), size[1] + dp(8))

    def show(self, workout_id):
        self.workout_id = workout_id
        self.message.text = ""
        workout = logic.get_workout(workout_id)
        if workout is None:
            self.heading.text = "Workout"
            self.subtitle.text = ""
            self.body.text = "Workout not found."
            return
        self.heading.text = workout["title"] or "Workout"
        self.subtitle.text = workout["date"]
        lines = []
        for exercise in workout["exercises"]:
            lines.append(
                f"{exercise['name']}\n"
                f"{logic.format_weight(exercise['weight'])} kg   "
                f"{exercise['sets']} sets   {exercise['reps']} reps"
            )
        self.body.text = "\n\n".join(lines) if lines else "No exercises."

    def edit(self, *_args):
        if self.workout_id is None:
            return
        self.manager.get_screen("form").prepare_edit(self.workout_id)
        self.manager.current = "form"

    def confirm_delete(self, *_args):
        if self.workout_id is None:
            return
        content = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(10))
        content.add_widget(Label(text="Delete this workout and its exercises?", color=TEXT, font_size="16sp"))
        actions = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(8))
        popup = Popup(
            title="Confirm delete",
            content=content,
            size_hint=(0.9, 0.32),
            auto_dismiss=False,
            separator_color=AMBER,
            title_color=TEXT,
            background_color=CARD,
        )
        actions.add_widget(button("Cancel", CARD, lambda *_: popup.dismiss(), height=48))
        actions.add_widget(button("Delete", RED, lambda *_: self._delete(popup), height=48))
        content.add_widget(actions)
        popup.open()

    def _delete(self, popup):
        popup.dismiss()
        ok, message = logic.delete_workout(self.workout_id)
        if ok:
            self.manager.get_screen("home").set_notice(message)
            self.manager.current = "home"
        else:
            self.message.text = message
            self.message.color = RED


class SearchScreen(DarkScreen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        root = BoxLayout(orientation="vertical", padding=dp(16), spacing=dp(8))
        root.add_widget(label("Search", height=34, font_size="22sp", bold=True))
        self.query = field("Date, title, or exercise")
        self.query.bind(on_text_validate=self.run_search)
        root.add_widget(self.query)
        root.add_widget(button("Find", AMBER, self.run_search, height=46))
        self.message = label("", height=28, color=MUTED, font_size="15sp")
        root.add_widget(self.message)
        self.results = GridLayout(cols=1, spacing=dp(8), size_hint_y=None)
        self.results.bind(minimum_height=self.results.setter("height"))
        scroll = ScrollView()
        scroll.add_widget(self.results)
        root.add_widget(scroll)
        root.add_widget(button("Back", CARD, lambda *_: setattr(self.manager, "current", "home")))
        self.add_widget(root)

    def on_pre_enter(self):
        self.query.focus = True

    def run_search(self, *_args):
        self.results.clear_widgets()
        term = self.query.text.strip()
        if not term:
            self.message.text = "Enter a date or search term."
            self.message.color = RED
            return
        found = logic.search_workouts(term)
        if not found:
            self.message.text = "No matching workouts found"
            self.message.color = MUTED
            return
        self.message.text = f"{len(found)} found"
        self.message.color = GREEN
        for workout in found:
            title = workout["title"] or "Workout"
            item = button(
                f"{workout['date']}   {title}",
                CARD,
                lambda *_args, workout_id=workout["workout_id"]: self.open_detail(workout_id),
                height=56,
            )
            self.results.add_widget(item)

    def open_detail(self, workout_id):
        self.manager.get_screen("detail").show(workout_id)
        self.manager.current = "detail"


class CompareScreen(DarkScreen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        root = BoxLayout(orientation="vertical", padding=dp(16), spacing=dp(8))
        root.add_widget(label("Compare weights", height=34, font_size="22sp", bold=True))
        root.add_widget(label("Exercise", height=22, color=MUTED, font_size="14sp"))
        self.exercise_name = field("Bench Press")
        root.add_widget(self.exercise_name)
        root.add_widget(label("First date", height=22, color=MUTED, font_size="14sp"))
        self.first_date = field("YYYY-MM-DD")
        root.add_widget(self.first_date)
        root.add_widget(label("Second date", height=22, color=MUTED, font_size="14sp"))
        self.second_date = field("YYYY-MM-DD")
        root.add_widget(self.second_date)
        root.add_widget(button("Compare", GREEN, self.compare, height=46))
        self.result = label("", height=120, font_size="18sp")
        self.result.bind(texture_size=lambda instance, size: setattr(instance, "height", max(dp(80), size[1] + dp(8))))
        root.add_widget(self.result)
        root.add_widget(Label())
        root.add_widget(button("Back", CARD, lambda *_: setattr(self.manager, "current", "home")))
        self.add_widget(root)

    def compare(self, *_args):
        ok, message = logic.compare_weights(self.exercise_name.text, self.first_date.text, self.second_date.text)
        self.result.text = message
        self.result.color = GREEN if ok else RED


class WorkoutApp(App):
    def build(self):
        os.makedirs(self.user_data_dir, exist_ok=True)
        db.use_database(os.path.join(self.user_data_dir, "workouts.db"))
        logic.init()
        Window.clearcolor = BG
        screens = ScreenManager()
        screens.add_widget(HomeScreen(name="home"))
        screens.add_widget(FormScreen(name="form"))
        screens.add_widget(DetailScreen(name="detail"))
        screens.add_widget(SearchScreen(name="search"))
        screens.add_widget(CompareScreen(name="compare"))
        return screens


if __name__ == "__main__":
    WorkoutApp().run()
