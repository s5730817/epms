from authlib.integrations.flask_client import OAuth

oauth = OAuth()

def init_oauth(app):
    oauth.init_app(app)
    oauth.register(
        server_metadata_url='https://accounts.google.com/.well-known/openid-configuration',
        client_id=app.config['GOOGLE_CLIENT_ID'],
        client_secret=app.config['GOOGLE_CLIENT_SECRET'],
        client_kwargs={'scope': 'openid email profile'},
    )

    oauth.register(
        name='microsoft',
        server_metadata_url='https://login.microsoftonline.com/<tenant>/v2.0/.well-known/openid-configuration',
        client_id=app.config['MS_CLIENT_ID'],
        client_secret=app.config['MS_CLIENT_SECRET'],
        client_kwargs={'scope': 'openid email profile'},
    )