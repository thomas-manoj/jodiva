def include_zovya_routes(app) -> None:
    from call_signaling_routes import device_router, router

    app.include_router(router)
    app.include_router(device_router)