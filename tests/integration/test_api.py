"""The door another tome imports."""

from cabinet import api
from cabinet.inits.services import Services


class TestApi:
    @staticmethod
    def test_importing_the_door_binds_the_services() -> None:
        assert isinstance(api.services(), Services)
