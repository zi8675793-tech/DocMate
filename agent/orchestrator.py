from time import perf_counter

from agent.document_editor import edit_word_document
from tools.file_validator import validate_file, validate_action_file_match
from tools.pdf_to_word_tool import pdf_to_word
from tools.word_to_pdf_tool import word_to_pdf


def run_conversion(
    action: str,
    file_path: str,
    output_dir: str = "outputs",
    output_filename: str | None = None,
    user_text: str | None = None,
) -> dict:
    start_time = perf_counter()

    try:
        path = validate_file(file_path)
        validate_action_file_match(action, str(path))

        if action == "pdf_to_word":
            output_file = pdf_to_word(str(path), output_dir, output_filename)
        elif action == "word_to_pdf":
            output_file = word_to_pdf(str(path), output_dir, output_filename)
        elif action == "edit_document":
            edit_result = edit_word_document(
                input_word_path=str(path),
                user_request=user_text or "",
                output_dir=output_dir,
                output_filename=output_filename,
            )
            output_file = edit_result["output_file"]
        elif action == "edit_word_to_pdf":
            edit_result = edit_word_document(
                input_word_path=str(path),
                user_request=user_text or "",
                output_dir=output_dir,
            )
            output_file = word_to_pdf(
                edit_result["output_file"],
                output_dir,
                output_filename,
            )
        else:
            raise ValueError("不支持的操作类型")

        elapsed_seconds = round(perf_counter() - start_time, 2)

        return {
            "success": True,
            "action": action,
            "input_file": str(path),
            "output_file": output_file,
            "elapsed_seconds": elapsed_seconds,
            "edit_summary": locals().get("edit_result", {}).get("edit_summary"),
            "intermediate_file": locals().get("edit_result", {}).get("output_file"),
            "error": None,
        }

    except Exception as error:
        elapsed_seconds = round(perf_counter() - start_time, 2)

        return {
            "success": False,
            "action": action,
            "input_file": file_path,
            "output_file": None,
            "elapsed_seconds": elapsed_seconds,
            "error": str(error),
        }
