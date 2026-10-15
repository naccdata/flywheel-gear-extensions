file(name="manifest", source="manifest.json")

docker_image(name="retro-form-update-router",
             source="Dockerfile",
             dependencies=[":manifest", "gear/retro_form_update_router/src/python/retro_form_update_router_app:bin"],
             image_tags=["0.0.1", "latest"])
