# TODO: before prod deployment, point manifest.json "url" to
#   https://naccdata.github.io/flywheel-gear-extensions/retro_form_update_router
#   and "source" to
#   https://github.com/naccdata/flywheel-gear-extensions/tree/main/gear/retro_form_update_router
file(name="manifest", source="manifest.json")

docker_image(
    name="retro-form-update-router",
    source="Dockerfile",
    dependencies=[
        ":manifest",
        "gear/retro_form_update_router/src/python/retro_form_update_router_app:bin",
    ],
    image_tags=["0.0.1", "latest"],
)
