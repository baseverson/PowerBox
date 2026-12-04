"""
RelayController owns the relay channels. Both the REST API and the ShowRunner
change outlets through this one class, and a lock makes sure two commands
never interleave. Whichever command arrives last sets the outlet.
"""

import threading

try:
    # Attempt to import the GPIO module for running on Raspberry Pi.
    # If an exception is caught, then we're not running on a Raspberry Pi.
    import RPi.GPIO as GPIO
    rasp_env = True
except (ImportError, RuntimeError):
    # Set flag indicating that we are not running on a Raspberry Pi.
    rasp_env = False

# Constants for controlling the Raspberry Pi GPIO pins
if rasp_env:
    CHANNEL_ON = GPIO.LOW
    CHANNEL_OFF = GPIO.HIGH

VALID_STATES = ("ON", "OFF")


class RelayController:
    def __init__(self, pinList):
        """
        Args:
            :param pinList: dict of channel number (1-16) -> BCM GPIO pin number.
                            A pin of 0 means the channel is not wired and is ignored.
        """
        self.lock = threading.Lock()
        self.pinList = dict(pinList)
        # Channels that are actually wired to a relay.
        self.activeChannels = [ch for ch in sorted(self.pinList) if self.pinList[ch] != 0]
        # channelStatus holds the current state of each relay channel. Initialize all channels to "OFF".
        self.channelStatus = {ch: "OFF" for ch in sorted(self.pinList)}

    def initialize(self):
        """
        Sets up the GPIO pins (on a Raspberry Pi) and turns every channel off.
        """
        with self.lock:
            if rasp_env:
                GPIO.setmode(GPIO.BCM)
                for ch in self.activeChannels:
                    print("Setting up channel ", ch, ": pin ", self.pinList[ch])
                    GPIO.setup(self.pinList[ch], GPIO.OUT)
                    GPIO.output(self.pinList[ch], CHANNEL_OFF)
                print("Running on a Raspberry Pi. GPIO channels initialized")
            else:
                print("Running in a test environment!")

    def setChannel(self, channel, state):
        """
        Sets one channel, or every wired channel when channel is '*'.

        Args:
            :param channel: channel number (int or numeric string) or '*'
            :param state: "ON" or "OFF"

        Returns:
            A copy of the status of all channels.

        Raises:
            ValueError if the channel or state is invalid.
        """
        state = str(state).upper()
        if state not in VALID_STATES:
            raise ValueError("Invalid channel state: " + str(state))

        if str(channel).strip() == '*':
            channels = self.activeChannels
        else:
            try:
                ch = int(channel)
            except (TypeError, ValueError):
                raise ValueError("Invalid channel: " + str(channel))
            if ch not in self.pinList:
                raise ValueError("Invalid channel: " + str(channel))
            channels = [ch]

        with self.lock:
            for ch in channels:
                if rasp_env and self.pinList[ch] != 0:
                    GPIO.output(self.pinList[ch], CHANNEL_ON if state == "ON" else CHANNEL_OFF)
                self.channelStatus[ch] = state
            return dict(self.channelStatus)

    def getStatus(self):
        """
        Returns a copy of the status of all channels.
        """
        with self.lock:
            return dict(self.channelStatus)
