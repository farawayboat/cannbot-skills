import json
import os
from PyPDF2 import PdfReader
from typing import Dict, List

def pdf_to_json(pdf_file_path: str, output_json_path: str = None) -> None:
    """
    将 PDF 文件转换为 JSON 格式
    :param pdf_file_path: 输入的 PDF 文件路径（必填）
    :param output_json_path: 输出的 JSON 文件路径（可选，默认和 PDF 同目录、同名）
    """
    # 1. 校验输入文件是否存在
    if not os.path.exists(pdf_file_path):
        raise FileNotFoundError(f"错误：未找到 PDF 文件 - {pdf_file_path}")
    
    # 2. 初始化输出路径（默认和 PDF 同目录）
    if output_json_path is None:
        pdf_dir = os.path.dirname(pdf_file_path)
        pdf_name = os.path.splitext(os.path.basename(pdf_file_path))[0]
        output_json_path = os.path.join(pdf_dir, f"{pdf_name}.json")
    
    # 3. 读取 PDF 并提取文本
    pdf_reader = PdfReader(pdf_file_path)
    total_pages = len(pdf_reader.pages)
    pdf_content: Dict[str, any] = {
        "file_name": os.path.basename(pdf_file_path),
        "total_pages": total_pages,
        "pages": []
    }

    # 4. 逐页提取文本
    for page_num in range(total_pages):
        page = pdf_reader.pages[page_num]
        # 提取页面文本（自动处理换行、空格）
        page_text = page.extract_text().strip() if page.extract_text() else ""
        pdf_content["pages"].append({
            "page_number": page_num + 1,  # 页码从 1 开始（符合用户习惯）
            "text": page_text
        })
    
    # 5. 写入 JSON 文件（确保中文编码正常）
    with open(output_json_path, "w", encoding="utf-8") as f:
        json.dump(pdf_content, f, ensure_ascii=False, indent=4)
    
    print(f"✅ PDF 转 JSON 成功！")
    print(f"📄 源文件：{pdf_file_path}")
    print(f"📝 输出文件：{output_json_path}")

if __name__ == "__main__":
    # --------------------------
    # 【使用示例】修改这里的 PDF 文件路径即可
    # --------------------------
    INPUT_PDF_PATH = "references/红线编码-除0.pdf"  # 替换为你的 PDF 文件路径（相对/绝对路径都可）
    OUTPUT_JSON_PATH = None  # 留空则默认和 PDF 同目录，也可指定如 "output.json"
    
    try:
        pdf_to_json(INPUT_PDF_PATH, OUTPUT_JSON_PATH)
    except Exception as e:
        print(f"❌ 转换失败：{str(e)}")