from scoring.models import TraceStep

class Tracer:
    def __init__(self):
        self.steps = []
        self._counter = 0
    
    def log(self, step_type: str, description: str, detail: str = None):
        """
        Call this at every meaningful point in the agent loop:
        planning, searching, fetching, verifying, synthesizing.
        """

        self._counter += 1
        step = TraceStep(
            step_number=self._counter,
            step_type=step_type,
            description=description,
            detail=detail,
        )
        self.steps.append(step)
        # Also print to console so you can watch it live in your terminal
        # during development/demo - cheap but effective.
        print(f"[{self._counter}] ({step_type}) {description}")
        return step
    
    def get_trace(self):
        return self.steps