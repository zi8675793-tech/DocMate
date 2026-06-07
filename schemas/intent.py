from typing import Literal

from pydantic import BaseModel, Field


ActionType = Literal[
    "word_to_pdf",
    "pdf_to_word",
    "edit_document",
    "edit_word_to_pdf",
    "ask",
]
FileFormat = Literal["docx", "pdf", "unknown"]


class Intent(BaseModel):
    action: ActionType = Field(description="要执行的动作")
    source_format: FileFormat = Field(description="源文件格式")
    target_format: FileFormat = Field(description="目标文件格式")
    question: str | None = Field(default=None, description="需要追问用户的问题")
    output_filename: str | None = Field(
        default=None,
        description="用户要求修改输出文件名时填写，例如 ROM实验报告.pdf",
    )
    user_goal: str | None = Field(
        default=None,
        description="用一句话概括用户真实想完成的任务",
    )
    unsupported_reason: str | None = Field(
        default=None,
        description="当当前版本做不到时，说明做不到的原因",
    )
    suggested_next_step: str | None = Field(
        default=None,
        description="当需要追问或做不到时，给用户的下一步建议",
    )
