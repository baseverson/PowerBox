"""
ShowRunner plays a playlist of light show scripts on this PowerBox, looping
for as long as it is inside the configured show hours.

Ported from the LightShow project (Master.py and ShowRunner.py). Instead of
sending REST commands, it drives the relays directly through RelayController,
so REST commands and the show can both change outlets at the same time.
Whichever command arrives last sets the outlet.

Playlist file (playlist.cfg), one entry per line:
    ALL_ON <seconds>     turn every channel on, then wait
    ALL_OFF <seconds>    turn every channel off, then wait
    <script name>        run <script name>.script from the show directory

Script file format (unchanged from LightShow):
    first non-comment line: song file name (ignored here; PowerBox plays no audio)
    then: [time] [power box ID] [channel ID] [action]
        time: seconds from the start of the script
        power box ID: '*' or this box's ID (lines for other boxes are skipped)
        channel ID: channel number or '*' for all channels
        action: ON or OFF
"""

import os
import threading
import time
from dataclasses import dataclass
from datetime import datetime


@dataclass
class Action:
    time: float
    box: str
    channel: str
    action: str


def _readLines(path):
    """Return the non-empty, non-comment lines of a file, stripped."""
    lines = []
    with open(path, "r") as file:
        for line in file:
            line = line.strip()
            if line and not line.startswith('#'):
                lines.append(line)
    return lines


class ShowRunner:
    def __init__(self, relays, showDir, playlistFile, boxId, startTime=None, stopTime=None):
        """
        Args:
            :param relays: RelayController used to switch the outlets
            :param showDir: directory holding the playlist and .script files
            :param playlistFile: playlist file name inside showDir
            :param boxId: this PowerBox's ID, matched against the box column of scripts
            :param startTime: datetime.time the show starts each day, or None to always run
            :param stopTime: datetime.time the show stops each day, or None to always run
        """
        self.relays = relays
        self.showDir = showDir
        self.playlistFile = playlistFile
        self.boxId = str(boxId)
        self.startTime = startTime
        self.stopTime = stopTime
        self.stopEvent = threading.Event()
        self.thread = None

    # ------------------------------------------------------------------ files

    def readPlaylist(self):
        path = os.path.join(self.showDir, self.playlistFile)
        print("Reading playlist: " + path)
        playlist = _readLines(path)
        print("Playlist:")
        for command in playlist:
            print("  " + command)
        return playlist

    def readScript(self, scriptName):
        """
        Reads a .script file and returns the list of Actions meant for this box.
        """
        path = os.path.join(self.showDir, scriptName + '.script')
        print("Reading script: " + path)
        lines = _readLines(path)
        actions = []
        # The first line is the song file name. PowerBox has no audio, so it is skipped.
        for line in lines[1:]:
            tokens = line.split()
            if len(tokens) != 4:
                print("  Skipping malformed line: " + line)
                continue
            try:
                actionTime = float(tokens[0])
            except ValueError:
                print("  Skipping line with bad time: " + line)
                continue
            box = tokens[1]
            if box != '*' and box != self.boxId:
                continue
            actions.append(Action(actionTime, box, tokens[2], tokens[3].upper()))
        actions.sort(key=lambda a: a.time)
        return actions

    # ------------------------------------------------------------- show hours

    def inShowHours(self, now=None):
        if self.startTime is None or self.stopTime is None:
            return True
        if now is None:
            now = datetime.now().time()
        if self.startTime <= self.stopTime:
            return self.startTime <= now < self.stopTime
        # Show hours wrap past midnight, e.g. 17:00 to 01:00.
        return now >= self.startTime or now < self.stopTime

    def _keepRunning(self):
        return not self.stopEvent.is_set() and self.inShowHours()

    # ---------------------------------------------------------------- running

    def setAll(self, state):
        self.relays.setChannel('*', state)

    def executeAction(self, action):
        try:
            self.relays.setChannel(action.channel, action.action)
        except ValueError as e:
            print("Script action failed: ", e)

    def runScript(self, actions):
        """
        Runs a list of Actions on schedule. Returns early if the show is stopped
        or leaves its show hours.
        """
        startTime = time.monotonic()
        for action in actions:
            delay = startTime + action.time - time.monotonic()
            if delay > 0 and self.stopEvent.wait(delay):
                return
            if not self._keepRunning():
                return
            self.executeAction(action)

    def runPlaylistOnce(self, playlist):
        for entry in playlist:
            if not self._keepRunning():
                return
            tokens = entry.split()
            command = tokens[0]
            if command in ("ALL_ON", "ALL_OFF"):
                seconds = float(tokens[1]) if len(tokens) > 1 else 0
                state = "ON" if command == "ALL_ON" else "OFF"
                print("Turning all lights " + state.lower() + " for " + str(seconds) + " seconds.")
                self.setAll(state)
                if seconds > 0:
                    self.stopEvent.wait(seconds)
            else:
                print("Running script: " + command)
                try:
                    actions = self.readScript(command)
                except OSError as e:
                    print("Could not read script ", command, ": ", e)
                    # Avoid a tight loop if every entry is missing.
                    self.stopEvent.wait(1)
                    continue
                self.runScript(actions)

    def main(self):
        try:
            playlist = self.readPlaylist()
        except OSError as e:
            print("Show disabled, could not read playlist: ", e)
            return
        if not playlist:
            print("Show disabled, playlist is empty.")
            return

        wasInShowHours = None
        while not self.stopEvent.is_set():
            if self.inShowHours():
                wasInShowHours = True
                passStart = time.monotonic()
                self.runPlaylistOnce(playlist)
                # Guard against a playlist with no waits spinning the CPU.
                if time.monotonic() - passStart < 1:
                    self.stopEvent.wait(1)
            else:
                # Turn the lights off once when the show hours end, then leave
                # the outlets alone so REST commands stick outside show hours.
                if wasInShowHours is not False:
                    print("Outside show hours. Turning all lights off.")
                    self.setAll("OFF")
                    wasInShowHours = False
                self.stopEvent.wait(30)

    def start(self):
        """Starts the show in a background thread."""
        self.thread = threading.Thread(target=self.main, name="ShowRunner", daemon=True)
        self.thread.start()

    def stop(self, timeout=None):
        self.stopEvent.set()
        if self.thread is not None:
            self.thread.join(timeout)
