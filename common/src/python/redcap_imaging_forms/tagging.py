import logging
from typing import NoReturn

from flywheel.models.container_output import ContainerOutput

log = logging.getLogger(__name__)


def tag_pass(gear_name: str, session: ContainerOutput) -> None:
    """Handles the gear's tagging when it has completed successfully.

    Args:
        session: target Flywheel session
    """

    pass_tag = gear_name + "-PASS"
    fail_tag = gear_name + "-FAIL"
    if fail_tag in session.tags:
        session.delete_tag(fail_tag)
    if pass_tag not in session.tags:
        session.add_tag(pass_tag)


def tag_fail(
    gear_name: str, dry_run: bool, session: ContainerOutput | None, msg: str
) -> NoReturn:
    """Handles gear-related tagging upon failure and exits.

    Args:
        dry_run: flag for dry run (data collected but no modifications)
        session: target Flywheel session
        msg: string that describes the failure reason
    """

    if not dry_run and session is not None:
        pass_tag = gear_name + "-PASS"
        fail_tag = gear_name + "-FAIL"
        if pass_tag in session.tags:
            session.delete_tag(pass_tag)
        if fail_tag not in session.tags:
            session.add_tag(fail_tag)
    log.error(msg)
    exit(1)
