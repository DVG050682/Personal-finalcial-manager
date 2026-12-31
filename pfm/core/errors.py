"""Errores previstos: llevan una clave de traducción, no un texto en un idioma concreto."""


class AppError(Exception):
    def __init__(self, key: str, **params):
        super().__init__(f"{key} {params}" if params else key)
        self.key = key
        self.params = params
