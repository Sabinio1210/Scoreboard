import json
import os
import time

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput

# (saved name, text on the button)
STATS = [("Goal", "Goal"), ("Assist", "Assist"), ("Block", "Block"),
         ("Shot on goal", "On goal"), ("Save", "Save")]
TEAM_COLORS = [(0.10, 0.40, 0.80, 1), (0.80, 0.22, 0.18, 1)]
GREY = (0.30, 0.32, 0.36, 1)
GREEN = (0.12, 0.55, 0.30, 1)
STARTERS, BENCH = 5, 3  # players per team at the start


def clock_text(seconds):
    minutes, secs = divmod(int(seconds), 60)
    return f"{minutes:02d}:{secs:02d}"


def button(text, action, color=GREY, **kw):
    kw.setdefault("font_size", "12sp")
    b = Button(text=text, background_normal="", background_color=color,
               halign="center", **kw)
    b.bind(on_release=lambda *_: action())
    return b


def row(height=46):
    return BoxLayout(size_hint_y=None, height=dp(height), spacing=dp(2))


def scroll_list(widgets):
    box = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(3))
    box.bind(minimum_height=box.setter("height"))
    for widget in widgets:
        box.add_widget(widget)
    view = ScrollView()
    view.add_widget(box)
    return view


def menu(title, items, top=None):
    """Popup list. items = [(text, action or None)]."""
    content = BoxLayout(orientation="vertical", spacing=dp(6))
    pop = Popup(title=title, content=content, size_hint=(0.7, 0.95))
    rows = []
    for text, action in items:
        r = row()
        if action:
            r.add_widget(button(text, lambda a=action: (pop.dismiss(), a())))
        else:
            r.add_widget(Label(text=text))
        rows.append(r)
    if top:
        content.add_widget(top)
    content.add_widget(scroll_list(rows))
    content.add_widget(button("Close", pop.dismiss,
                              size_hint_y=None, height=dp(44)))
    pop.open()
    return pop


class Scoreboard(App):
    def build(self):
        Window.softinput_mode = "below_target"
        self.path = os.path.join(self.user_data_dir, "game.json")
        try:
            with open(self.path) as f:
                self.data = json.load(f)
        except (OSError, ValueError):
            self.data = self.new_data()
        self.scrolls = []
        self.screen = BoxLayout(orientation="vertical",
                                spacing=dp(4), padding=dp(4))
        self.draw()
        Clock.schedule_interval(self.tick, 0.2)
        return self.screen

    # ---------- data ----------
    def new_data(self):
        teams = []
        for name in ("HOME", "AWAY"):
            players = [{"name": f"Player {i + 1}", "on": i < STARTERS}
                       for i in range(STARTERS + BENCH)]
            teams.append({"name": name, "players": players})
        return {"teams": teams, "events": [], "elapsed": 0, "started": None}

    def save(self):
        with open(self.path, "w") as f:
            json.dump(self.data, f)

    def changed(self):
        self.save()
        self.draw()

    def on_pause(self):
        self.save()
        return True

    def count(self, team, stat, player=None):
        return sum(1 for e in self.data["events"]
                   if e["team"] == team and e["stat"] == stat
                   and (player is None or e.get("player") == player))

    def add_event(self, **event):
        event["t"] = self.now()
        self.data["events"].append(event)
        self.changed()

    def describe(self, e):
        team = self.data["teams"][e["team"]]
        players = team["players"]
        if e["stat"] == "Sub":
            parts = []
            if e["inn"] is not None:
                parts.append("IN " + players[e["inn"]]["name"])
            if e["out"] is not None:
                parts.append("OUT " + players[e["out"]]["name"])
            what = ", ".join(parts)
        else:
            what = f"{e['stat']}: {players[e['player']]['name']}"
        return f"{clock_text(e['t'])}  {team['name']}  {what}"

    # ---------- timer ----------
    def now(self):
        started = self.data["started"]
        running = time.time() - started if started else 0
        return self.data["elapsed"] + running

    def tick(self, _):
        self.clock_label.text = clock_text(self.now())

    def toggle_clock(self):
        if self.data["started"]:
            self.data["elapsed"] = self.now()
            self.data["started"] = None
        else:
            self.data["started"] = time.time()
        self.changed()

    # ---------- actions ----------
    def substitute(self, team, inn, out):
        players = self.data["teams"][team]["players"]
        if inn is not None:
            players[inn]["on"] = True
        if out is not None:
            players[out]["on"] = False
        self.add_event(stat="Sub", team=team, inn=inn, out=out)

    def sub_menu(self, team, i):
        players = self.data["teams"][team]["players"]
        on = players[i]["on"]
        items = []
        for j, p in enumerate(players):
            if p["on"] != on:
                inn, out = (j, i) if on else (i, j)
                text = f"Bring in {p['name']}" if on else f"Replace {p['name']}"
                items.append((text, lambda a=inn, b=out:
                              self.substitute(team, a, b)))
        if on:
            items.append(("Take off, no replacement",
                          lambda: self.substitute(team, None, i)))
        else:
            items.append(("Add to field, nobody leaves",
                          lambda: self.substitute(team, i, None)))
        menu(f"Substitution: {players[i]['name']}", items)

    def edit_name(self, obj, history=()):
        line = row()
        field = TextInput(text=obj["name"], multiline=False)

        def save_name():
            obj["name"] = field.text.strip() or obj["name"]
            pop.dismiss()
            self.changed()

        line.add_widget(field)
        line.add_widget(button("Save name", save_name, GREEN, size_hint_x=0.35))
        pop = menu(obj["name"], [(text, None) for text in history], top=line)

    def player_history(self, team, i):
        history = [self.describe(e) for e in self.data["events"]
                   if e["team"] == team
                   and i in (e.get("player"), e.get("inn"), e.get("out"))]
        self.edit_name(self.data["teams"][team]["players"][i], history)

    def add_player(self, team):
        players = self.data["teams"][team]["players"]
        players.append({"name": f"Player {len(players) + 1}", "on": False})
        self.changed()

    def undo(self):
        if not self.data["events"]:
            return
        e = self.data["events"].pop()
        if e["stat"] == "Sub":
            players = self.data["teams"][e["team"]]["players"]
            if e["inn"] is not None:
                players[e["inn"]]["on"] = False
            if e["out"] is not None:
                players[e["out"]]["on"] = True
        self.changed()

    def show_log(self):
        items = [(self.describe(e), None)
                 for e in reversed(self.data["events"])]
        menu("Game log (newest first)", items or [("Nothing yet", None)])

    def new_game(self):
        self.data.update(events=[], elapsed=0, started=None)
        for team in self.data["teams"]:
            for i, p in enumerate(team["players"]):
                p["on"] = i < STARTERS
        self.changed()

    # ---------- screen ----------
    def player_row(self, team, i, player):
        subs = [e for e in self.data["events"]
                if e["stat"] == "Sub" and e["team"] == team
                and e["inn"] == i]
        name = player["name"]
        if player["on"] and subs:
            name += f"\nin {clock_text(subs[-1]['t'])}"
        line = row()
        line.add_widget(button(name, lambda: self.player_history(team, i),
                               (0.16, 0.17, 0.20, 1), size_hint_x=2))
        line.add_widget(button("Sub\nout" if player["on"] else "Sub\nin",
                               lambda: self.sub_menu(team, i), GREEN))
        if player["on"]:
            for stat, short in STATS:
                line.add_widget(button(
                    f"{short}\n{self.count(team, stat, i)}",
                    lambda s=stat: self.add_event(stat=s, team=team, player=i),
                    TEAM_COLORS[team] if stat == "Goal" else GREY,
                    size_hint_x=1.2))
        else:
            totals = "  ".join(f"{short} {self.count(team, stat, i)}"
                               for stat, short in STATS)
            line.add_widget(Label(text=totals, font_size="11sp",
                                  size_hint_x=6))
        return line

    def team_column(self, team):
        players = self.data["teams"][team]["players"]
        widgets = []
        for title, on in (("On field", True), ("Bench", False)):
            head = row(24)
            head.add_widget(Label(text=title, bold=True))
            widgets.append(head)
            widgets += [self.player_row(team, i, p)
                        for i, p in enumerate(players) if p["on"] == on]
        widgets.append(button("+ Add player", lambda: self.add_player(team),
                              size_hint_y=None, height=dp(40)))
        return scroll_list(widgets)

    def draw(self):
        positions = [s.scroll_y for s in self.scrolls] or [1, 1]
        self.screen.clear_widgets()

        top = row(52)
        names = []
        for t, team in enumerate(self.data["teams"]):
            names.append(button(
                f"{team['name']}   {self.count(t, 'Goal')}",
                lambda obj=team: self.edit_name(obj),
                TEAM_COLORS[t], font_size="22sp", bold=True))
        self.clock_label = Label(text=clock_text(self.now()),
                                 font_size="28sp", size_hint_x=0.5)
        running = self.data["started"] is not None
        top.add_widget(names[0])
        top.add_widget(self.clock_label)
        top.add_widget(button("Pause" if running else "Start",
                              self.toggle_clock, GREEN, size_hint_x=0.3))
        top.add_widget(names[1])
        self.screen.add_widget(top)

        middle = BoxLayout(spacing=dp(10))
        self.scrolls = [self.team_column(0), self.team_column(1)]
        for view, position in zip(self.scrolls, positions):
            view.scroll_y = position
            middle.add_widget(view)
        self.screen.add_widget(middle)

        bottom = row(40)
        events = self.data["events"]
        last = self.describe(events[-1]) if events else "No events yet"
        bottom.add_widget(Label(text=last, size_hint_x=3))
        bottom.add_widget(button("Undo", self.undo))
        bottom.add_widget(button("Log", self.show_log))
        bottom.add_widget(button("New game", lambda: menu(
            "Start a new game?",
            [("Yes, clear stats and timer", self.new_game)])))
        self.screen.add_widget(bottom)


if __name__ == "__main__":
    Scoreboard().run()
