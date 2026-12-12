"""The names the Profiles and Skills tests of 7 December used on the old fleet module, mapped onto today's page
backend (fleet_page.Backend), so the restored tests read as they did."""
import fleet_page


class Glue:
    def __init__(self):
        self.backend = fleet_page.Backend()

    @property
    def PROFILE_TOOLS(self):
        return self.backend._profile_tools()

    def profile_config(self):
        return self.backend._profile_config()

    def profile_usage(self):
        return self.backend._usage()

    def ui_profiles(self, refresh=False):
        return self.backend.profiles(refresh)

    def ui_profiles_write(self, path, body):
        return self.backend.profiles_write(path, body)

    def skills_ctx(self):
        return self.backend._skills_ctx()

    def skills_scan(self):
        return self.backend.skills()["machines"][0]


glue = Glue()
