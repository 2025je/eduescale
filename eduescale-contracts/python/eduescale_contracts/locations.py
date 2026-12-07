from pydantic import RootModel


class LocationList(RootModel[list[tuple[str, str]]]):
    pass
