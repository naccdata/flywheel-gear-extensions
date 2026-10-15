FROM python:3.12

ENV BASE_DIR=/flywheel/v0
RUN mkdir -p ${BASE_DIR}/input

WORKDIR ${BASE_DIR}

COPY gear/retro_form_update_router/src/docker/manifest.json ${BASE_DIR}
COPY gear.retro_form_update_router.src.python.retro_form_update_router_app/bin.pex /bin/run

ENTRYPOINT [ "/bin/run" ]