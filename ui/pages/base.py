import customtkinter as ctk


class Page(ctk.CTkFrame):
    def __init__(self, parent, app):
        super().__init__(parent, fg_color="transparent", corner_radius=0)
        self.app = app
        self.build()

    def build(self):
        pass

    @property
    def cases(self):
        return self.app.engine.cases

    @property
    def engine(self):
        return self.app.engine
