#!/usr/bin/python3

import PowerBoxConfig
import RelayController
import ShowRunner

# import flask and json to run/support the lightweight web server and implement the REST API.
from flask import Flask, request
import json

# Create flask app object
app = Flask(__name__)

# The RelayController shared by the REST API and the ShowRunner. Created in PowerBox.initialize().
relays = None


class PowerBox:
    """
    The PowerBox class controls an 8-channel relay. Outlets can be switched through
    the REST API, by a light show script running locally, or both at the same time.
    Whichever command arrives last sets the outlet.
    """
    def __init__(self):
        """
        Initializer/Constructor for the PowerBox class.

        Args:
            :param self: reference back to this object

        Returns:
            None
        """
        self.cfg = PowerBoxConfig.PowerBoxConfig()
        self.showRunner = None


    def initialize(self):
        """
        Initializes the relay channels and, if enabled in the config, the light show.

        Args:
            :param self: reference back to this object

        Returns:
            None
        """
        global relays

        # Get the pin list from the config file and set up the relays.
        relays = RelayController.RelayController(self.cfg.getPinList())
        relays.initialize()

        if self.cfg.getShowEnabled():
            self.showRunner = ShowRunner.ShowRunner(
                relays,
                self.cfg.getShowDir(),
                self.cfg.getPlaylistFile(),
                self.cfg.getBoxId(),
                self.cfg.getStartTime(),
                self.cfg.getStopTime())
        else:
            print("Light show disabled in config. REST control only.")


    @app.route('/PowerBox/getChannelStatus', methods=['GET'])
    def getChannelStatus():
        """
        REST API function. Return the current channel status as a JSON.

        Args:
            None. Handled through the REST request.

        Returns:
            Current state of all channels as a JSON.
        """
        return json.dumps(relays.getStatus())

    @app.route('/PowerBox/setChannelState', methods=['POST'])
    def setChannelState():
        """
        Rest API function. Sets the state of a single relay channel and returns the current state of all channels.

        Args:
            None. Handled through the REST request.

        Returns:
            Current state of all channels as a JSON.
        """

        # Extract the channel number and desired state (ON/OFF) from the REST request
        channel = request.json['channel']
        state = request.json['state']
        print("setChannelState request received:")
        print("    channel: ", '"', channel, '"')
        print("    state: ", state)

        try:
            status = relays.setChannel(channel, state)
        except ValueError as e:
            return str(e), 400

        # Return the current state for all channels.
        return json.dumps(status)

    @app.route('/PowerBox/runBatchCommand', methods=['POST'])
    def runBatchCommand():
        """
        Rest API function. Receive a series of timestamped command and run as a batch.

        Args:
            None. Handled through the REST request.

        Returns:
            None.
        """

        print("runBatchCommand request received.")
        return json.dumps(relays.getStatus())

    def run(self):
        """
        Starts the light show (if enabled) and runs the flask webserver.

        Args:
            :param self: reference back to this object

        Returns:
            None
        """

        if self.showRunner is not None:
            print("Starting light show")
            self.showRunner.start()

        print("Starting Flask server on ",self.cfg.getAddress(), ":", self.cfg.getPort())

        # Run the flask webservice using the address and port defined in the config file.
        # use_reloader=False is required: the debug reloader runs this file twice,
        # which would start two light shows fighting over the relays.
        app.run(debug=True, use_reloader=False, threaded=True,
                host=self.cfg.getAddress(), port=int(self.cfg.getPort()))

if __name__ == '__main__':
    powerBox = PowerBox()
    powerBox.initialize()
    powerBox.run()
