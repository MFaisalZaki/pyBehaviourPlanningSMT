import os

import pytest
from hypothesis import HealthCheck, settings

# HYPOTHESIS_PROFILE=thorough for ten times the examples.
common = {'deadline': None, 'suppress_health_check': [HealthCheck.filter_too_much, HealthCheck.too_slow,
                                                      HealthCheck.data_too_large]}
settings.register_profile('default', max_examples=100, **common)
settings.register_profile('thorough', max_examples=1000, **common)
settings.load_profile(os.environ.get('HYPOTHESIS_PROFILE', 'default'))


@pytest.fixture(scope='session', autouse=True)
def _own_directory(tmp_path_factory):
    """Planners may write files of fixed names to the current directory, which the
    processes of ``pytest -n`` would share."""
    os.chdir(tmp_path_factory.mktemp('cwd'))
