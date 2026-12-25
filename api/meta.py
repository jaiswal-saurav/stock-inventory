"""Reference data for forms."""
from utils.auth import login_required
from utils.http import ok
from utils.india import STATES

from . import api_v1


@api_v1.get("/meta/states")
@login_required
def list_states():
    return ok([{"code": code, "name": name} for code, name in STATES.items()])
