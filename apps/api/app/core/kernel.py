class Kernel:

    def __init__(self):
        self.name = "MB Nexus Kernel"

    def boot(self):
        return {
            "kernel": self.name,
            "status": "booted",
        }
