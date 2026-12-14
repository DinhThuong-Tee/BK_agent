__all__ = ["RegulationsSearchTool"]


def __getattr__(name: str):
    if name != "RegulationsSearchTool":
        raise AttributeError(name)
    from skills.student_qa.scripts.regulations.search import RegulationsSearchTool
    return RegulationsSearchTool
