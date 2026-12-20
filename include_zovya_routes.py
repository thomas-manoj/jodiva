def include_zovya_routes(app) -> None:
    from auth_routes import router as auth_router
    from call_signaling_routes import device_router, router
    from razorpay_routes import router as razorpay_router
    from subscription_routes import router as subscription_router

    app.include_router(router)
    app.include_router(device_router)
    app.include_router(razorpay_router)
    app.include_router(subscription_router)
    app.include_router(auth_router)
    from call_signaling_routes import device_router, router

    app.include_router(router)
    app.include_router(device_router)