"""Import ctt.hust.edu.vn forms-list page; shared logic in import_hd-bieu-mau-nghi-hoc-bv96-2026.py."""

from importlib import util
from pathlib import Path

SHARED = Path(__file__).with_name("import_hd-bieu-mau-nghi-hoc-bv96-2026.py")
spec = util.spec_from_file_location("forms_pages", SHARED)
module = util.module_from_spec(spec)
spec.loader.exec_module(module)

if __name__ == "__main__":
    module.main(Path(__file__).stem.removeprefix("import_"))
