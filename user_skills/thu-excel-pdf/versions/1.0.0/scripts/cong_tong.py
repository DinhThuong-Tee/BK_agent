"""Cộng cột số thứ hai của mọi trang tính, ghi tệp Excel mới."""
import argparse
import openpyxl

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("file", help="tệp .xlsx")
    parser.add_argument("--output", required=True, help="tệp .xlsx kết quả")
    args = parser.parse_args()
    book = openpyxl.load_workbook(args.file)
    for sheet in book:
        total = sum(row[1] for row in sheet.iter_rows(min_row=2, values_only=True) if isinstance(row[1], (int, float)))
        sheet.append(["Tổng", total])
        print(f"{sheet.title}: {total}")
    book.save(args.output)

if __name__ == "__main__":
    main()
