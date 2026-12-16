__all__ = ["RegulationsSearchTool"]


def __getattr__(name: str):
    if name != "RegulationsSearchTool":
        raise AttributeError(name)
    from app.skill_runtime.student_qa.regulations.search import RegulationsSearchTool
    return RegulationsSearchTool
