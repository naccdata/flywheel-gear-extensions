"""Entry script for Retrospective Form Update Router."""

import logging

from typing import Optional

from fw_gear import GearContext
from gear_execution.gear_execution import (
    ClientWrapper,
    ContextClient,
    GearEngine,
    GearExecutionEnvironment,
    GearExecutionError,
)
from retro_form_update_router_app.main import run
from inputs.parameter_store import ParameterStore

log = logging.getLogger(__name__)


class RetroFormUpdateRouterVisitor(GearExecutionEnvironment):
    """Visitor for the Retrospective Form Update Router gear."""

    def __init__(self, client: ClientWrapper):
        super().__init__(client=client)

    @classmethod
    def create(
        cls,
        context: GearContext,
        parameter_store: Optional[ParameterStore] = None
    ) -> 'RetroFormUpdateRouterVisitor':
        """Creates a Retrospective Form Update Router execution visitor.

        Args:
            context: The gear context.
            parameter_store: The parameter store
        Returns:
          the execution environment
        Raises:
          GearExecutionError if any expected inputs are missing
        """

        client = ContextClient.create(context=context)

        return RetroFormUpdateRouterVisitor(client=client)

    def run(self, context: GearContext) -> None:
        run(proxy=self.proxy)


def main():
    """Main method for Retrospective Form Update Router."""

    GearEngine().run(gear_type=RetroFormUpdateRouterVisitor)


if __name__ == "__main__":
    main()
