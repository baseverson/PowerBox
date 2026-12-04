import configparser
import sys
from datetime import time

defaultConfigFile = "../config/PowerBox1.cfg"

class PowerBoxConfig:
    def __init__(self):
        self.config = configparser.ConfigParser()

        if len(sys.argv) >=2:
            configFile = sys.argv[1]
        else:
            configFile = defaultConfigFile
        print("Config file: " + configFile)

        self.config.read(configFile)

#        print("Sections: ", self.config.sections())
#
#        for section in self.config.sections():
#            print(section)
#            for key in self.config[section]:
#                print("    ",key,"=",self.config[section][key])

    def getNumChannels(self):
        return self.config.get('General', 'channels')

    def getPort(self):
        return self.config.get('General', 'port')

    def getAddress(self):
        return self.config.get('General', 'address')

    def getPinList(self):
        pinList = {}
        for i in range(1, 17):
            pinList[i] = int(self.config.get('ChannelPins', str(i)))

        return pinList

    # ----- Standalone light show settings ([Show], [StartTime], [StopTime]) -----

    def getShowEnabled(self):
        return self.config.getboolean('Show', 'enabled', fallback=False)

    def getBoxId(self):
        return self.config.get('Show', 'boxId', fallback='1')

    def getShowDir(self):
        return self.config.get('Show', 'showDir', fallback='../shows')

    def getPlaylistFile(self):
        return self.config.get('Show', 'playlist', fallback='playlist.cfg')

    def _getTime(self, section):
        if not self.config.has_section(section):
            return None
        return time(hour=self.config.getint(section, 'hour'),
                    minute=self.config.getint(section, 'minute', fallback=0))

    def getStartTime(self):
        """Time of day the show starts, or None to run all day."""
        return self._getTime('StartTime')

    def getStopTime(self):
        """Time of day the show stops, or None to run all day."""
        return self._getTime('StopTime')
