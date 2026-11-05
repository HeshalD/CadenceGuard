# pipeline/ is Component B's standalone worker with its own requirements.txt and
# pytest.ini (run `python -m pytest` from inside pipeline/). The API's test run skips it.
collect_ignore = ["pipeline"]
