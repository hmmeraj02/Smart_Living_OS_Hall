from . import controllers
from . import models


def _generate_summary_data(env):
    env["ssp.review.dashboard"].with_context(before_mail=True).generate_summary_data()
