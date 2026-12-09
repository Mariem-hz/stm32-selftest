import pytest


def pytest_addoption(parser):
    parser.addoption("--port", default=None, help="serial port of the board (e.g. COM5)")
    parser.addoption("--baud", default=115200, type=int, help="UART baud rate")


def pytest_collection_modifyitems(config, items):
    if config.getoption("--port"):
        return
    skip = pytest.mark.skip(reason="needs the board: run with --port COMx")
    for item in items:
        if "hardware" in item.keywords:
            item.add_marker(skip)


@pytest.fixture(autouse=True)
def _record_requirement(request, record_property):
    """Copy @pytest.mark.req("REQ-...") into the JUnit/HTML report."""
    for marker in request.node.iter_markers("req"):
        record_property("requirement", marker.args[0])


@pytest.fixture
def link(request):
    from host.link import SerialLink

    port = request.config.getoption("--port")
    baud = request.config.getoption("--baud")
    conn = SerialLink(port, baud)
    yield conn
    conn.close()
