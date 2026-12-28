"""Tách các trang của tệp PDF, ghi tệp PDF mới."""
import argparse
import pypdf

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("file", help="tệp .pdf")
    parser.add_argument("--pages", required=True, help="số trang, cách nhau bằng dấu phẩy, tính từ 1")
    parser.add_argument("--output", required=True, help="tệp .pdf kết quả")
    args = parser.parse_args()
    reader, writer = pypdf.PdfReader(args.file), pypdf.PdfWriter()
    for number in args.pages.split(","):
        page = reader.pages[int(number) - 1]
        writer.add_page(page)
        print(f"Trang {number}: {page.extract_text().strip()}")
    writer.write(args.output)
    print("Tổng số trang của tệp gốc:", len(reader.pages))

if __name__ == "__main__":
    main()
