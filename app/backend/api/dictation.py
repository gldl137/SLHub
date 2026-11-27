"""听写接口：单元列表、词语读取/增删改、开始听写。

路径约定：/api/dictation/{subject}/{grade}/{unit}
（数据按 科目/年级/单元 三级目录存放，故 URL 含 grade 段）
"""
from __future__ import annotations

import asyncio

from fastapi import APIRouter, UploadFile, File, Form, HTTPException
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel

import database
import logutil
import time
import services.dictation_service as svc
import services.ocr_client as ocr_client
import services.record_image as record_image
import services.wecom_notify as wecom_notify

logger = logutil.logger

router = APIRouter(tags=["听写"])


def _safe_key(value: str, field: str) -> str:
    """校验科目/年级/单元 key，防止路径穿越与非法字符。

    - 只允许中文、字母、数字、下划线、中划线（及年级常用形式如 一年级/1年级/G1）。
    - 禁止 ..、斜杠、反斜杠、绝对路径等，避免拼接到文件路径后越权访问/删除。
    """
    if not value:
        raise HTTPException(status_code=400, detail=f"{field} 不能为空")
    v = str(value).strip()
    if v in ("", ".", "..") or ".." in v or "/" in v or "\\" in v or v.startswith((".", "_")):
        raise HTTPException(status_code=400, detail=f"{field} 含非法路径字符")
    return v


class AddWordRequest(BaseModel):
    subject: str
    grade: str
    unit: str
    word: str
    pinyin: str | None = None
    translation: str | None = None
    phonetic: str | None = None


class BatchAddRequest(BaseModel):
    subject: str
    grade: str
    unit: str
    # 支持纯字符串（"apple"）或带释义的对象（{"word": "词语", "translation": "释义"}）
    words: list[str | dict]


class UpdateWordRequest(BaseModel):
    subject: str
    grade: str
    unit: str
    id: int
    word: str | None = None
    pinyin: str | None = None
    translation: str | None = None
    phonetic: str | None = None


class DeleteWordRequest(BaseModel):
    subject: str
    grade: str
    unit: str
    id: int


class DeleteUnitRequest(BaseModel):
    subject: str
    grade: str
    unit: str


class DeleteGradeRequest(BaseModel):
    subject: str
    grade: str


class RenameUnitRequest(BaseModel):
    subject: str
    grade: str
    unit: str
    name: str


class RenameGradeRequest(BaseModel):
    subject: str
    grade: str
    name: str


class MergeGradeRequest(BaseModel):
    subject: str
    from_grade: str
    to_grade: str


class ReorderGradesRequest(BaseModel):
    subject: str
    order: list[str]


class ReorderUnitsRequest(BaseModel):
    subject: str
    grade: str
    order: list[str]


class RecordRequest(BaseModel):
    subject: str
    grade: str
    unit: str
    words: list | None = None


class StartRequest(BaseModel):
    subject: str
    grade: str
    unit: str
    count: int | None = None
    interval: int | None = None
    random: bool | None = None
    repeat: int | None = None


@router.get("/dictation/list")
async def list_units():
    """获取全部科目的年级与单元列表。"""
    return svc.list_units()


@router.get("/dictation/generate-progress")
async def generate_progress():
    """获取后台生成任务（元数据补全 + 音频生成）的实时进度。"""
    return svc.get_generate_progress()


@router.get("/dictation/pinyin")
async def pinyin_preview(word: str = ""):
    """根据词语返回自动生成的拼音（供前端添加时预览）。"""
    return {"pinyin": svc.auto_pinyin(word)}


@router.get("/dictation/translate")
async def translate_preview(word: str = "", force: bool = True):
    """根据英文词语返回中文翻译（供英语添加时预览 / 单行刷新注释）。

    force=True 忽略本地缓存，返回词库最新真实结果（返回什么就是什么）。
    同步 urllib 网络调用放线程池执行，避免阻塞事件循环卡死全部请求。
    """
    import modules.translate as translator
    result = await asyncio.to_thread(translator.en_to_zh, word, force=True)
    logger.debug("翻译接口返回 word=%r -> translation=%r", word, result)
    return {"translation": result}


@router.get("/dictation/phonetic")
async def phonetic_preview(word: str = "", force: bool = True):
    """根据英文词语返回音标（供英语添加时预览）。"""
    import modules.translate as translator
    return {"phonetic": await asyncio.to_thread(translator.en_phonetic, word, force=True)}


@router.get("/dictation/definition")
async def definition_preview(word: str = "", force: bool = True):
    """根据中文词语返回中文释义（供中文模式自动填充中文意思 / 单行刷新注释）。

    返回统一结构 {"definition": "..."}，无释义时 definition 为空字符串占位。
    force=True 忽略本地缓存，返回最新真实结果。
    """
    import modules.translate as translator
    return await asyncio.to_thread(translator.zh_definition, word, force=True)


class RefreshMetaRequest(BaseModel):
    subject: str
    grade: str
    unit: str


@router.post("/dictation/refresh-meta")
async def refresh_meta_endpoint(payload: RefreshMetaRequest):
    """批量刷新单元内词语的元数据（英语：翻译+音标；中文：拼音）。"""
    words = await svc.refresh_meta(payload.subject, payload.grade, payload.unit)
    return {"ok": True, "count": len(words)}


# --------------------------------------------------------------------------- #
# 单词本：自建词语集合（新建/重命名/删除、加入词语、逐条播放）
# 注意：这些具体路径必须声明在通用 /dictation/{subject}/{grade}/{unit} 之前，
# 否则会被通用路由抢先匹配（例如 wordbooks/2/items 被当成 科目/年级/单元）。
# --------------------------------------------------------------------------- #
class WordbookNameRequest(BaseModel):
    name: str


class WordbookItemRequest(BaseModel):
    book_id: int
    subject: str
    grade: str
    unit: str
    word_id: int
    word: str = ""
    pinyin: str = ""
    phonetic: str = ""
    translation: str = ""
    audio: str = ""


@router.get("/dictation/wordbooks")
async def list_wordbooks():
    return {"status": "ok", "books": database.list_wordbooks()}


@router.post("/dictation/wordbooks")
async def create_wordbook(req: WordbookNameRequest):
    book_id = database.create_wordbook(req.name)
    if book_id is None:
        raise HTTPException(status_code=400, detail="名称不能为空")
    return {"status": "ok", "id": book_id}


@router.get("/dictation/wordbooks/members")
async def wordbook_members(subject: str, grade: str, unit: str):
    """某单元已加入任意单词本的词 id，前端一次性同步按钮状态。"""
    return {
        "status": "ok",
        "word_ids": database.wordbook_word_ids_for_unit(subject, grade, unit),
    }


@router.get("/dictation/wordbooks/check")
async def check_word_in_wordbooks(subject: str, grade: str, unit: str, word_id: int):
    """某词已加入哪些单词本（单词本按钮同步勾选状态）。"""
    return {
        "status": "ok",
        "book_ids": database.wordbook_ids_for_word(subject, grade, unit, word_id),
    }


@router.post("/dictation/wordbooks/items/add")
async def add_wordbook_item(req: WordbookItemRequest):
    added = database.add_wordbook_item(
        req.book_id, req.subject, req.grade, req.unit, req.word_id,
        req.word, req.pinyin, req.phonetic, req.translation, req.audio,
    )
    return {"status": "ok", "added": added}


@router.post("/dictation/wordbooks/items/remove")
async def remove_wordbook_item(req: WordbookItemRequest):
    removed = database.remove_wordbook_item(
        req.book_id, req.subject, req.grade, req.unit, req.word_id
    )
    return {"status": "ok", "removed": removed}


@router.get("/dictation/wordbooks/{book_id}/items")
async def list_wordbook_items(book_id: int):
    items = database.list_wordbook_items(book_id)
    # 音频 URL 快照失效时按当前词库补正；任何异常都不影响词条本身返回
    for it in items:
        try:
            words = svc.get_words(it["subject"], it["grade"], it["unit"], with_audio=True)
            hit = next((w for w in words if str(w.get("id")) == str(it["id"])), None)
            if hit and hit.get("audio"):
                it["audio"] = hit["audio"]
        except Exception as exc:
            logger.warning("wordbook item audio refresh failed: %s", exc)
    return {"status": "ok", "items": items}


@router.put("/dictation/wordbooks/{book_id}")
async def rename_wordbook(book_id: int, req: WordbookNameRequest):
    if not database.rename_wordbook(book_id, req.name):
        raise HTTPException(status_code=404, detail="单词本不存在或名称为空")
    return {"status": "ok"}


@router.delete("/dictation/wordbooks/{book_id}")
async def delete_wordbook(book_id: int):
    if not database.delete_wordbook(book_id):
        raise HTTPException(status_code=404, detail="单词本不存在")
    return {"status": "ok"}


@router.get("/dictation/{subject}/{grade}/{unit}")
async def get_unit(subject: str, grade: str, unit: str):
    """获取某单元的词语。"""
    return {"words": svc.get_words(subject, grade, unit, with_audio=True)}


class CheckStatusRequest(BaseModel):
    subject: str
    grade: str
    unit: str
    status: str = ""  # "" / pending / pass / fail


@router.get("/dictation/check-status")
async def get_check_status(subject: str = "", grade: str = "", unit: str = ""):
    """读取单元检查状态（合格/待检/重听），跨设备一致。"""
    if not subject or not grade or not unit:
        raise HTTPException(status_code=400, detail="subject/grade/unit 必填")
    return {"status": "ok", "check_status": svc.get_check_status(subject, grade, unit)}


@router.post("/dictation/check-status")
async def set_check_status_endpoint(req: CheckStatusRequest):
    """设置单元检查状态（合格/待检/重听），持久化到后端，跨设备一致。"""
    new_status = await svc.set_check_status(req.subject, req.grade, req.unit, req.status)
    return {"status": "ok", "check_status": new_status}


class ProgressRequest(BaseModel):
    subject: str
    grade: str
    unit: str
    check_status: str | None = None
    # 已掌握词 id 列表 / 已听词 id 列表（None 表示不更新该项）
    mastered: list | None = None
    heard: list | None = None
    # 学习侧判定标记（""/pass/fail），供"重置状态"时清空
    study_fail: str | None = None


@router.get("/dictation/progress")
async def get_progress_endpoint(subject: str = "", grade: str = "", unit: str = ""):
    """读取单元完整学习进度：check_status / mastered / heard（数据库，跨设备一致）。"""
    if not subject or not grade or not unit:
        raise HTTPException(status_code=400, detail="subject/grade/unit 必填")
    return {"status": "ok", **svc.get_progress(subject, grade, unit)}


class StudyRecordRequest(BaseModel):
    subject: str
    grade: str
    unit: str


@router.post("/dictation/study-record")
async def record_study_endpoint(req: StudyRecordRequest):
    """学习模式实际播过词语：该单元「已学习次数」+1，返回最新次数。"""
    subject = _safe_key(req.subject, "subject")
    grade = _safe_key(req.grade, "grade")
    unit = _safe_key(req.unit, "unit")
    times = database.increment_study_times(subject, grade, unit)
    # 学习模式完成也计入当天词语数（按单元词数），供 MQTT 每日汇总播报
    try:
        database.record_daily_study(subject, database.count_unit_words(subject, grade, unit))
    except Exception as e:  # noqa: BLE001
        import logging
        logging.getLogger("SLHub").warning("记录每日学习事件失败(不影响学习记录): %s", e)
    return {"status": "ok", "studyTimes": times}


@router.post("/dictation/progress")
async def set_progress_endpoint(req: ProgressRequest):
    """更新单元学习进度（check_status / mastered / heard / study_fail），持久化到数据库，跨设备一致。"""
    result = svc.set_progress(
        req.subject, req.grade, req.unit,
        check_status=req.check_status, mastered=req.mastered, heard=req.heard,
        study_fail=req.study_fail,
    )
    return {"status": "ok", **result}


@router.post("/dictation/add")
async def add_word(req: AddWordRequest):
    """向单元添加词语（同名单元自动合并）。"""
    words, merged_unit = await svc.add_word(
        req.subject, req.grade, req.unit,
        req.dict(exclude={"subject", "grade", "unit"}),
    )
    return {"status": "ok", "words": words, "merged_unit": merged_unit}


@router.post("/dictation/add-batch")
async def add_words(req: BatchAddRequest):
    """向单元批量添加词语（后端自动生成拼音）。

    若传入的单元名在本年级下已存在，则并入该单元（merged_unit 返回被并入的单元 id），
    不会产生两个同名卡片。
    """
    words, merged_unit = await svc.add_words(req.subject, req.grade, req.unit, req.words)
    return {"status": "ok", "words": words, "merged_unit": merged_unit}


@router.post("/dictation/update")
async def update_word(req: UpdateWordRequest):
    """修改单元中的词语。"""
    words = await svc.update_word(
        req.subject, req.grade, req.unit, req.id,
        req.dict(exclude={"subject", "grade", "unit", "id"}),
    )
    return {"status": "ok", "words": words}


@router.post("/dictation/delete")
async def delete_word(req: DeleteWordRequest):
    """删除单元中的词语。"""
    words = await svc.delete_word(req.subject, req.grade, req.unit, req.id)
    return {"status": "ok", "words": words}


@router.post("/dictation/delete-unit")
async def delete_unit(req: DeleteUnitRequest):
    """删除整个单元（词语文件）。"""
    _safe_key(req.subject, "subject")
    _safe_key(req.grade, "grade")
    _safe_key(req.unit, "unit")
    ok = await svc.delete_unit(req.subject, req.grade, req.unit)
    if ok:
        record_image.remove(req.subject, req.grade, req.unit)
    return {"status": "ok" if ok else "not_found"}


@router.post("/dictation/delete-grade")
async def delete_grade(req: DeleteGradeRequest):
    """删除整个年级（目录及下所有单元）。"""
    _safe_key(req.subject, "subject")
    _safe_key(req.grade, "grade")
    ok = svc.delete_grade(req.subject, req.grade)
    if ok:
        record_image.remove_prefix(req.subject, req.grade)
    return {"status": "ok" if ok else "not_found"}


@router.post("/dictation/rename-grade")
async def rename_grade(req: RenameGradeRequest):
    """修改年级显示名（数据库 grades.name 是唯一真源）。"""
    _safe_key(req.subject, "subject")
    _safe_key(req.grade, "grade")
    name = (req.name or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="年级名称不能为空")
    database.set_grade_name(req.subject, req.grade, name)
    return {"status": "ok"}


@router.post("/dictation/reorder-grades")
async def reorder_grades(req: ReorderGradesRequest):
    """保存年级顺序（编辑模式下拖动年级 tab 排序）。"""
    _safe_key(req.subject, "subject")
    result = await asyncio.to_thread(svc.reorder_grades, req.subject, req.order)
    return {"status": "ok", **result}


@router.post("/dictation/reorder-units")
async def reorder_units(req: ReorderUnitsRequest):
    """保存某年级下的单元顺序（编辑模式下拖动卡片排序）。"""
    _safe_key(req.subject, "subject")
    _safe_key(req.grade, "grade")
    result = await asyncio.to_thread(svc.reorder_units, req.subject, req.grade, req.order)
    return {"status": "ok", **result}


@router.post("/dictation/merge-grade")
async def merge_grade(req: MergeGradeRequest):
    """把两个同名年级合并成一个（from 年级的单元全部并入 to 年级，from 被删除）。"""
    _safe_key(req.subject, "subject")
    from_grade = _safe_key(req.from_grade, "from_grade")
    to_grade = _safe_key(req.to_grade, "to_grade")
    try:
        result = await asyncio.to_thread(svc.merge_grade, req.subject, from_grade, to_grade)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"status": "ok", **result}


@router.post("/dictation/rename-unit")
async def rename_unit(req: RenameUnitRequest):
    """修改单元显示名（JSON 的 name 字段 + 数据库 units.name）。"""
    try:
        await svc.rename_unit(req.subject, req.grade, req.unit, req.name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"status": "ok"}


class ExportUnitsRequest(BaseModel):
    """词库导出：按所选单元导出为一个合并后的 JSON。"""
    subject: str = "chinese"
    # [{"grade": "二年级下学期", "unit": "Y0001"}, ...]
    units: list[dict] = []


class ImportUnitsRequest(BaseModel):
    """词库导入：units 与导出文件结构完全一致（不含菜单/科目）。

    [{"grade": "二年级下学期", "unit": "第五单元",
      "words": [{"word": "蔚蓝", "pinyin": "wèi lán", "translation": "..."}]}]
    """
    subject: str = "chinese"
    units: list[dict] = []


@router.post("/dictation/export")
async def export_wordbank(req: ExportUnitsRequest):
    """导出所选单元的词库为纯文本（格式与导入一致，无 JSON 符号）。"""
    subject = _safe_key(req.subject, "subject")
    if not req.units:
        raise HTTPException(status_code=400, detail="请先选择要导出的单元")
    units = svc.export_wordbank(subject, req.units)
    if not units:
        raise HTTPException(status_code=400, detail="所选单元没有可导出的内容")
    # 直接返回排版好的纯文本，前端原样保存为 .txt
    return Response(
        content=svc.dumps_wordbank(units),
        media_type="text/plain; charset=utf-8",
    )


@router.post("/dictation/import")
async def import_wordbank(req: ImportUnitsRequest):
    """导入词库：与导出文件同格式（单元数组），科目取当前菜单（subject）。"""
    subject = _safe_key(req.subject, "subject")
    if not req.units:
        raise HTTPException(status_code=400, detail="导入内容为空")
    try:
        return await svc.import_units(subject, req.units)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/dictation/ocr-import")
async def ocr_import(file: UploadFile = File(...), subject: str = Form("chinese")):
    """导入图片并调用 VisionHub OCR 识别，返回解析出的词语行。

    格式与词库导入统一：识别文本若为「词语：拼音/音标：释义」则按三列解析，
    否则按分隔符切成多个词语。subject 决定第二列语义（chinese=拼音，english=音标）。

    仅做「识别+解析」，不自动入库；由前端把结果填充到添加框，用户确认后添加，
    避免误识别直接污染单元数据。
    """
    # 限制上传体积，避免大文件读入内存造成资源占用（OCR 图片通常不超过 10MB）
    MAX_OCR_SIZE = 10 * 1024 * 1024
    raw = await file.read(MAX_OCR_SIZE + 1)
    if not raw:
        raise HTTPException(status_code=400, detail="文件为空")
    if len(raw) > MAX_OCR_SIZE:
        raise HTTPException(status_code=413, detail="图片过大，请上传 10MB 以内的图片")
    subj = "english" if str(subject).strip() == "english" else "chinese"
    try:
        result = await ocr_client.ocr_image_bytes(
            raw, filename=file.filename or "image.png", subject=subj
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc))
    return {
        "status": "ok",
        "words": result["words"],
        "lines": result["lines"],
        "count": len(result["words"]),
    }


@router.post("/dictation/generate-audio")
async def generate_audio(req: DeleteWordRequest):
    """为单元中指定词语生成语音缓存。

    同时返回可直接播放的 audio 地址：前端播放时若发现某词还没音频，
    会先调本接口生成再播放（而不是退回浏览器 TTS——部分安卓 WebView
    没有语音包，speak() 完全不出声）。
    """
    subject = _safe_key(req.subject, "subject")
    grade = _safe_key(req.grade, "grade")
    unit = _safe_key(req.unit, "unit")
    ok = await svc.generate_word_audio(subject, grade, unit, req.id)
    audio_url = ""
    if ok:
        for w in svc.get_words(subject, grade, unit, with_audio=True):
            if str(w.get("id")) == str(req.id):
                audio_url = w.get("audio") or ""
                break
    return {"status": "ok" if ok else "failed", "audio": audio_url}


class RegenerateAudioRequest(BaseModel):
    subject: str
    grade: str
    unit: str


@router.post("/dictation/regenerate-audio")
async def regenerate_audio(req: RegenerateAudioRequest):
    """批量重新生成整个单元的语音（更换音色后使用）。"""
    subject = _safe_key(req.subject, "subject")
    grade = _safe_key(req.grade, "grade")
    unit = _safe_key(req.unit, "unit")
    result = await svc.regenerate_unit_audio(subject, grade, unit)
    return {
        "status": "ok",
        "total": result.get("total", 0),
        "done": result.get("done", 0),
        "message": f"已重新生成 {result.get('done', 0)} / {result.get('total', 0)} 条音频",
    }


@router.post("/dictation/record")
async def record_dictation(req: RecordRequest):
    """记录一次完整听写（整单元词语全部报完），返回最新听写次数与最近听写时间。"""
    result = svc.record_dictation(req.subject, req.grade, req.unit, words=req.words)
    return {
        "status": "ok",
        "times": result["times"],
        "lastDictationTime": result["lastDictationTime"],
        "words": result["words"],
    }


@router.post("/dictation/start")
async def start_dictation(req: StartRequest):
    """开始听写：返回按设置编排好的播放列表（含语音 URL）。"""
    overrides = req.model_dump(exclude={"subject", "grade", "unit"})
    return await svc.start_dictation(req.subject, req.grade, req.unit, overrides)


class PlayedOrderRequest(BaseModel):
    subject: str
    grade: str
    unit: str
    words: list = []


@router.post("/dictation/played-order")
async def save_played_order(req: PlayedOrderRequest):
    """边播边写：每次播放一个词后，把累积的完整播放顺序（词 id 列表）覆盖写入数据库。

    仅更新 dictation_stats.words 列，不影响听写次数/时间，
    因此刷新或意外退出也能恢复已播顺序而不丢数据。
    """
    database.update_dictation_order(req.subject, req.grade, req.unit, req.words)
    logger.debug(
        "[played-order] 保存听写记录成功 subject=%s grade=%s unit=%s count=%s",
        req.subject, req.grade, req.unit, len(req.words),
    )
    return {"status": "ok", "count": len(req.words)}


@router.get("/dictation/played-order")
async def get_played_order(subject: str, grade: str, unit: str):
    """读取当前单元已播放的词 id 列表（用于续听时判断从哪里继续）。"""
    words = database.get_dictation_words(subject, grade, unit)
    return {"status": "ok", "words": words or []}


class WordResultsRequest(BaseModel):
    subject: str
    grade: str
    unit: str
    results: dict = {}  # {word_id: true(写对) / false(写错)}
    # 判定基数（应判定/已播放的词数）：由前端传入（听写记录弹窗的词数），
    # 与前端"4/4"显示一致。缺省时回退为单元全部词数。
    total: int | None = None


@router.get("/dictation/word-results")
async def get_word_results(subject: str = "", grade: str = "", unit: str = ""):
    """读取单元逐词听写结果：{word_id: true/false}。"""
    if not subject or not grade or not unit:
        raise HTTPException(status_code=400, detail="subject/grade/unit 必填")
    results = database.get_dictation_word_results(subject, grade, unit)
    return {"status": "ok", "results": results}


def _clear_mastered_for_wrong(subject: str, grade: str, unit: str, false_ids: list) -> None:
    """判定某词为写错(false)时，从该单元 mastered（已掌握下标）中移除对应词。

    逻辑：被判为"写错"的词不应是"已掌握"。若用户之前在重学里标记过它已掌握，
    一旦听写记录又判定它为错误，则清除其掌握标记，重学进入时它作为"未掌握"。
    只有"判定"会清除；用户重新标记已掌握后，下次进入保持已掌握（不会每次被移除）。
    """
    try:
        words = svc.get_words(subject, grade, unit)
    except Exception:
        return
    if not false_ids:
        return
    # 词 id -> 编辑顺序下标 映射（与 DictationBoard 的 _origIdx 一致）
    id_to_idx = {}
    for i, w in enumerate(words):
        if isinstance(w, dict) and w.get("id") is not None:
            id_to_idx[str(w["id"])] = i
    false_idx = {id_to_idx.get(str(pid)) for pid in false_ids if str(pid) in id_to_idx}
    if not false_idx:
        return
    prog = database.get_unit_progress(subject, grade, unit)
    mastered = prog.get("mastered", []) or []
    new_mastered = [idx for idx in mastered if idx not in false_idx]
    if new_mastered != mastered:
        database.set_unit_progress(subject, grade, unit, mastered=new_mastered)


@router.post("/dictation/word-results")
async def save_word_results(req: WordResultsRequest):
    """保存单元逐词听写结果，并据此自动计算单元检查状态（全部正确=合格，有错=重听）。

    判定"全部正确(pass)"要求已标记的词数达到该单元总词数，否则不判 pass，
    避免只标记少数词就误判为"全部正确"。
    返回计算后的 check_status，供前端同步单元卡片（绿色"合格" / 红色"重听"）。
    """
    # 判定基数：优先用前端传入的 total（与听写记录弹窗"4/4"一致），
    # 否则回退为该单元全部词数。用于"全部正确"判定（必须全部标记且全对才算合格）。
    total_words = req.total if req.total is not None else len(svc.get_words(req.subject, req.grade, req.unit))
    new_status = database.save_dictation_word_results(
        req.subject, req.grade, req.unit, req.results, total_words=total_words
    )
    # 判为写错的词不应是"已掌握"：清除其掌握标记，使重学"只学错误词"时作为未掌握
    if new_status == 'fail':
        false_ids = [k for k, v in (req.results or {}).items() if not v]
        _clear_mastered_for_wrong(req.subject, req.grade, req.unit, false_ids)
    logger.debug(
        "[word-results] 保存逐词结果 subject=%s grade=%s unit=%s count=%s check_status=%s",
        req.subject, req.grade, req.unit, len(req.results), new_status,
    )
    return {"status": "ok", "check_status": new_status}


class ResetRequest(BaseModel):
    subject: str
    grade: str
    unit: str


@router.post("/dictation/clear-study")
async def clear_study(req: ResetRequest):
    """学习次数清零（只清计数，不动掌握词语；卡片「清除学习次数」按钮）。"""
    _safe_key(req.subject, "subject")
    _safe_key(req.grade, "grade")
    _safe_key(req.unit, "unit")
    result = await asyncio.to_thread(svc.clear_study, req.subject, req.grade, req.unit)
    return result


@router.post("/dictation/reset")
async def reset_dictation_stats(req: ResetRequest):
    """清除该单元的听写统计（次数归零，并清空最近听写时间、最近听写词列表、听写照片）。"""
    # 先按库里记录的旧文件名删除 Temp 实体文件，再清空数据库记录，
    # 否则先 reset 会把 image_file 置空，导致 record_image.remove 读不到文件名、实体文件残留。
    record_image.remove(req.subject, req.grade, req.unit)
    database.reset_dictation_stats(req.subject, req.grade, req.unit)
    return {"status": "ok"}


def _record_image_url(subject: str, grade: str, unit: str) -> str:
    """听写照片内容接口的 URL（供前端直接作图片地址）。"""
    from urllib.parse import quote

    q = quote(subject) + "&grade=" + quote(grade) + "&unit=" + quote(unit)
    return f"/api/dictation/record-image/content?subject={q}"


_SUBJECT_LABELS = {"chinese": "语文", "english": "英语"}


def _format_dictation_time() -> str:
    """格式化听写时间为「🕐 YYYY-MM-DD HH:MM 星期X」用于企业微信通知副标题。"""
    lt = time.localtime()
    week = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"][lt.tm_wday]
    return "🕐 " + time.strftime("%Y-%m-%d %H:%M", lt) + " " + week


def _notify_dictation_image(subject: str, grade: str, unit: str) -> bool:
    """听写图片上传成功后推送企业微信通知（内部使用，调用方需自行 try 包裹）。

    必须把结果 return 出去：调用方据此返回 notified 字段给前端提示
    「已推送企业微信通知」。此前没有 return，恒为 None → 前端永远显示未推送。
    """
    grade_label = database.get_grade_name(subject, grade) if grade else grade
    card_name = database.get_unit_name(subject, grade, unit) if unit else unit
    return wecom_notify.notify_dictation_image(
        subject=subject,
        grade=grade,
        unit=unit,
        card_name=card_name,
        subject_label=_SUBJECT_LABELS.get(subject, subject),
        grade_label=grade_label,
        dictation_time=_format_dictation_time(),
    )


@router.get("/dictation/record-image")
async def get_record_image_info(subject: str, grade: str, unit: str):
    """查询某单元是否已有听写照片，返回 exists 与查看用图片地址。

    企业微信内置浏览器会拦截非标准端口 / 未白名单域名的图片子资源（即使页面本身能打开），
    导致 <img src="/api/.../content"> 在微信里不显示、在手机浏览器却正常。
    故对较小图片直接以 base64 data URI 内联返回，彻底绕开外链图片加载限制。
    """
    _safe_key(subject, "subject")
    _safe_key(grade, "grade")
    _safe_key(unit, "unit")
    p = record_image.path_of(subject, grade, unit)
    if p is None:
        return {"exists": False, "url": ""}
    content_base64 = ""
    try:
        if p.stat().st_size <= 4 * 1024 * 1024:
            import base64
            import mimetypes

            mime = mimetypes.guess_type(str(p))[0] or "image/jpeg"
            content_base64 = "data:%s;base64,%s" % (mime, base64.b64encode(p.read_bytes()).decode())
    except Exception:
        content_base64 = ""
    return {
        "exists": True,
        "url": _record_image_url(subject, grade, unit),
        "content_base64": content_base64,
    }


@router.get("/dictation/record-image/content")
async def get_record_image_content(subject: str, grade: str, unit: str):
    """返回某单元听写照片图片内容。"""
    _safe_key(subject, "subject")
    _safe_key(grade, "grade")
    _safe_key(unit, "unit")
    p = record_image.path_of(subject, grade, unit)
    if p is None:
        raise HTTPException(status_code=404, detail="未找到听写照片")
    return FileResponse(p)


@router.post("/dictation/record-image")
async def upload_record_image(
    subject: str = Form(...),
    grade: str = Form(...),
    unit: str = Form(...),
    file: UploadFile = File(...),
):
    """上传（覆盖）某单元听写照片，保存到 data/Temp。"""
    _safe_key(subject, "subject")
    _safe_key(grade, "grade")
    _safe_key(unit, "unit")
    from pathlib import Path as _Path

    ext = _Path(file.filename or "").suffix.lower()
    if ext not in record_image.ALLOWED_EXTS:
        raise HTTPException(status_code=400, detail="仅支持 JPG/PNG/WebP/GIF 图片")
    # 优先用 Content-Length 先做大小校验（避免流式读到一半才发现超限）
    if file.size is not None and file.size > record_image.MAX_SIZE:
        raise HTTPException(status_code=400, detail="图片不能超过 4MB")
    try:
        # 读取上传内容（UploadFile 为异步文件，需用 await read；4MB 内整体读入内存可接受）
        content = await file.read()
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=f"读取上传文件失败：{e}")
    if not content:
        raise HTTPException(status_code=400, detail="文件为空")
    if len(content) > record_image.MAX_SIZE:
        raise HTTPException(status_code=400, detail="图片不能超过 4MB")
    try:
        record_image.save(subject, grade, unit, content, ext)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    # 上传成功后推送企业微信通知（失败不影响上传结果）
    notified = False
    try:
        notified = _notify_dictation_image(subject, grade, unit)
    except Exception as e:  # noqa: BLE001
        import logging
        logging.getLogger("SLHub").warning("听写图片通知发送失败(不影响上传): %s", e)
    return {
        "status": "ok",
        "url": _record_image_url(subject, grade, unit),
        "notified": bool(notified),
    }


_SUBJECT_LABELS = {"chinese": "语文", "english": "英语"}



@router.delete("/dictation/record-image")
async def delete_record_image(subject: str, grade: str, unit: str):
    """删除某单元听写照片。"""
    _safe_key(subject, "subject")
    _safe_key(grade, "grade")
    _safe_key(unit, "unit")
    record_image.remove(subject, grade, unit)
    return {"status": "ok"}


# --------------------------------------------------------------------------- #
# 收藏词语：播放器收藏按钮 -> 收藏页逐条展示 / 播放
# --------------------------------------------------------------------------- #
class FavoriteRequest(BaseModel):
    subject: str
    grade: str
    unit: str
    word_id: int
    word: str = ""
    pinyin: str = ""
    phonetic: str = ""
    translation: str = ""
    audio: str = ""


@router.get("/dictation/favorites")
async def list_favorites():
    """获取全部收藏词语（最新收藏在前）。"""
    items = database.list_favorites()
    # 收藏时存的 audio 可能只是文件名（如从词语预览加入），按当前词库重算可播放 URL
    for it in items:
        try:
            words = svc.get_words(it["subject"], it["grade"], it["unit"], with_audio=True)
            hit = next((w for w in words if str(w.get("id")) == str(it["id"])), None)
            if hit and hit.get("audio"):
                it["audio"] = hit["audio"]
        except Exception:
            pass
    return {"status": "ok", "items": items}


@router.get("/dictation/favorite-ids")
async def get_favorite_ids(subject: str, grade: str, unit: str):
    """返回某单元已收藏的词 id 列表，播放器进入时一次性同步收藏状态。"""
    if not subject or not grade or not unit:
        raise HTTPException(status_code=400, detail="subject/grade/unit 必填")
    return {"status": "ok", "ids": database.get_favorite_ids(subject, grade, unit)}


@router.post("/dictation/favorite/add")
async def add_favorite(req: FavoriteRequest):
    """收藏当前词语（重复收藏幂等）。"""
    added = database.add_favorite(
        req.subject, req.grade, req.unit, req.word_id,
        req.word, req.pinyin, req.phonetic, req.translation, req.audio,
    )
    return {"status": "ok", "added": added, "favorite": True}


@router.post("/dictation/favorite/remove")
async def remove_favorite(req: FavoriteRequest):
    """取消收藏当前词语。"""
    removed = database.remove_favorite(req.subject, req.grade, req.unit, req.word_id)
    return {"status": "ok", "removed": removed, "favorite": False}


