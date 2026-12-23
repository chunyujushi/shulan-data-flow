"""Shared, deterministic checks for preview and import."""

import csv
import io
import json
import re
from pathlib import Path
from xml.etree.ElementTree import ParseError
from zipfile import ZipFile
import numpy as np
import pandas as pd
from defusedxml.ElementTree import fromstring
from defusedxml.common import DefusedXmlException


class Problem(ValueError):
    def __init__(self, code, message, tip, repairable=False, status=422):
        super().__init__(message)
        self.body = dict(
            code=code, detail=message, suggestion=tip, repairable=repairable
        )
        self.status = status


def names(values, fix, notes):
    result = []
    used = set()
    changes = []
    for i, v in enumerate(values, 1):
        name = "" if pd.isna(v) else str(v).strip()
        if not name or name.casefold() in used:
            base = name or f"列{i}"
            new = base
            n = 2
            while new.casefold() in used:
                new = f"{base}_{n}"
                n += 1
            changes.append(f"第 {i} 列「{name or '空表头'}」→「{new}」")
            name = new
        used.add(name.casefold())
        result.append(name)
    if changes:
        detail = "、".join(changes[:5])
        if not fix:
            raise Problem(
                "HEADER",
                f"发现 {len(changes)} 个空白或重名字段。",
                "请修改表头，或自动命名并预览。" + detail,
                True,
            )
        notes.append(f"已重命名 {len(changes)} 个字段。" + detail)
    return result


def decode(b, encoding):
    if encoding not in ("", "utf-8", "utf-8-sig", "gb18030", "gbk", "utf-16", "big5"):
        raise Problem(
            "ENCODING",
            "无法识别所选编码。",
            "请选择自动编码、UTF-8、GB18030 或 UTF-16。",
        )
    for codec in [encoding] if encoding else ["utf-8-sig", "utf-16", "gb18030"]:
        if (
            codec == "utf-16"
            and not encoding
            and not b.startswith((b"\xff\xfe", b"\xfe\xff"))
        ):
            continue
        try:
            s = b.decode(codec).removeprefix("\ufeff")
            if "\x00" not in s:
                return s
        except UnicodeError:
            pass
    raise Problem(
        "ENCODING",
        "文件内容与文本编码不匹配。",
        "切换编码，或将源文件另存为 UTF-8。请勿直接修改二进制文件扩展名。",
    )


def table(s, fmt, header, fix, notes, delimiter):
    sep = {"comma": ",", "tab": "\t", "pipe": "|", "semi": ";"}.get(delimiter)
    if delimiter and not sep:
        raise Problem("DELIMITER", "未知分隔符。", "请选择逗号、制表符、竖线或分号。")
    if not sep:
        try:
            sep = (
                "\t"
                if fmt == "tsv"
                else csv.Sniffer().sniff(s[:8192], delimiters=",;\t|").delimiter
            )
        except csv.Error:
            first = next((x for x in s.splitlines() if x.strip()), "")
            sep = max(",;\t|", key=first.count)
    reader = csv.reader(io.StringIO(s, newline=""), delimiter=sep, strict=True)
    width = None
    cols = None
    short = 0
    preserve = set()
    blank = 0
    first_short = 0
    try:
        for row in reader:
            if not row:
                blank += 1
                continue
            if width is None:
                width = len(row)
                if width > 500:
                    raise Problem(
                        "WIDTH", "字段超过 500 列。", "检查分隔符，或按列拆分文件。"
                    )
                if header:
                    cols = names(row, fix, notes)
                    continue
            for i, value in enumerate(row):
                if len(value) > 1 and value[0] == "0" and value.isdigit():
                    preserve.add(i)
            if len(row) > width:
                raise Problem(
                    "LONG_ROW",
                    f"第 {reader.line_num} 行有 {len(row)} 列，预期 {width} 列。",
                    "检查分隔符和引号。含分隔符的内容请用双引号包围。不会自动截断多余列。",
                )
            if len(row) < width:
                short += 1
                first_short = first_short or reader.line_num
    except csv.Error:
        raise Problem(
            "QUOTE",
            f"第 {reader.line_num} 行附近引号不匹配或字段过长。",
            "检查成对双引号和跨行文本，必要时改用 Parquet。",
        )
    if width is None:
        raise Problem("EMPTY", "没有可读取的记录。", "请上传含数据行的文件。")
    if short:
        if not fix:
            raise Problem(
                "SHORT_ROW",
                f"有 {short} 行列数不足，首处在第 {first_short} 行。",
                "检查是否缺少中间分隔符。仅当缺少的是末尾列时，才使用行尾补空。",
                True,
            )
        notes.append(
            f"已为 {short} 行在末尾补空，首处为第 {first_short} 行。请检查是否发生列错位。"
        )
    if width == 1:
        notes.append("只识别到一列。如预期有多列，请返回检查分隔符。")
    if blank:
        notes.append(f"已跳过 {blank} 个空行。")
    if preserve:
        notes.append(f"有 {len(preserve)} 列包含前导零，已按文本保留。")
    # Read the raw header separately so pandas cannot silently rename columns.
    d = pd.read_csv(
        io.StringIO(s),
        sep=sep,
        header=0 if header else None,
        names=list(range(width)),
        keep_default_na=False,
        na_values=[""],
        dtype={i: "string" for i in preserve},
        skip_blank_lines=True,
    )
    if cols:
        d.columns = cols
    else:
        d.columns = [f"列{i + 1}" for i in range(width)]
    return d


def parse_json(s, fmt):
    def unique(pairs):
        obj = {}
        for k, v in pairs:
            if k in obj:
                raise Problem(
                    "JSON_KEY",
                    f"JSON 中的键「{k[:60]}」重复。",
                    "请重命名重复键，避免覆盖原值。",
                )
            obj[k] = v
        return obj

    def load(text, line=None):
        try:
            return json.loads(text, object_pairs_hook=unique)
        except json.JSONDecodeError as e:
            raise Problem(
                "JSON",
                f"第 {line or e.lineno} 行第 {e.colno} 列的 JSON 语法错误。",
                "检查逗号、双引号和括号。每行一个对象的文件请使用 .jsonl。",
            )

    if fmt == "json":
        obj = load(s)
        if isinstance(obj, dict):
            for k in ("data", "items", "results", "records"):
                if isinstance(obj.get(k), list):
                    obj = obj[k]
                    break
            if isinstance(obj, dict):
                obj = [obj]
        if not isinstance(obj, list):
            raise Problem(
                "JSON_SHAPE",
                "JSON 根节点不是对象或数组。",
                "请提供对象数组或单个对象。",
            )
        records = enumerate(obj, 1)
    else:
        records = (
            (i, load(line, i))
            for i, line in enumerate(s.splitlines(), 1)
            if line.strip()
        )
    rows = []
    paths = {}

    def flatten(row, obj, prefix=()):
        for k, v in obj.items():
            path = prefix + (k,)
            key = "_".join(path)
            if isinstance(v, dict) and v:
                flatten(row, v, path)
            else:
                if paths.setdefault(key, path) != path:
                    raise Problem(
                        "JSON_PATH",
                        f"展开后的字段「{key[:60]}」重名。",
                        "请重命名与嵌套路径冲突的字段。",
                    )
                if len(paths) > 500:
                    raise Problem("WIDTH", "展开后超过 500 列。", "请减少嵌套字段。")
                row[key] = v

    for i, r in records:
        if not isinstance(r, dict):
            raise Problem(
                "JSON_SHAPE",
                f"第 {i} 条记录不是对象。",
                "每条记录应为字段名和字段值组成的对象。",
            )
        row = {}
        flatten(row, r)
        rows.append(row)
    return pd.DataFrame(rows)


def parse(name, b, encoding, header, sheet, node, fix=False, notes=None, delimiter=""):
    if notes is None:
        notes = []
    fmt = Path(name or "").suffix.lower().lstrip(".")
    if fmt not in {
        "csv",
        "txt",
        "tsv",
        "xls",
        "xlsx",
        "json",
        "jsonl",
        "ndjson",
        "xml",
        "log",
        "parquet",
    }:
        raise Problem(
            "FORMAT",
            "不支持该文件格式。",
            "支持 CSV、TSV、TXT、XLS、XLSX、JSON、JSONL、NDJSON、XML、LOG 和 Parquet。",
            status=415,
        )
    if not b:
        raise Problem("EMPTY", "文件大小为 0。", "请重新导出并确认文件包含数据。")
    try:
        if fmt in ("xls", "xlsx"):
            engine = "xlrd" if fmt == "xls" and not b.startswith(b"PK") else "openpyxl"
            if engine == "openpyxl":
                with ZipFile(io.BytesIO(b)) as z:
                    if sum(x.file_size for x in z.infolist()) > 512 * 1024**2:
                        raise Problem(
                            "SIZE",
                            "工作簿解压后过大。",
                            "请拆分工作表或改用 Parquet。",
                            status=413,
                        )
            with pd.ExcelFile(io.BytesIO(b), engine=engine) as book:
                if sheet and sheet not in book.sheet_names:
                    raise Problem(
                        "SHEET",
                        "找不到指定工作表。",
                        "可选工作表为 " + "、".join(book.sheet_names[:12]),
                    )
                raw = book.parse(
                    sheet_name=sheet or 0,
                    header=None,
                    keep_default_na=False,
                    na_values=[""],
                )
                d = raw
                if header and not raw.empty:
                    d = book.parse(
                        sheet_name=sheet or 0,
                        header=0,
                        keep_default_na=False,
                        na_values=[""],
                    )
                    d.columns = names(raw.iloc[0], fix, notes)
                elif not header:
                    d.columns = [f"列{i + 1}" for i in range(len(d.columns))]
        elif fmt == "parquet":
            d = pd.read_parquet(io.BytesIO(b))
        else:
            s = decode(b, encoding)
            if not s.strip():
                raise Problem("EMPTY", "文件中只有空白。", "请添加数据行。")
            if fmt in ("csv", "tsv", "txt"):
                d = table(s, fmt, header, fix, notes, delimiter)
            elif fmt in ("json", "jsonl", "ndjson"):
                d = parse_json(s, fmt)
            elif fmt == "xml":
                rows = []
                for x in fromstring(s).findall(node or "./*"):
                    row = dict(x.attrib)
                    for child in x:
                        if child.tag in row or len(child):
                            raise Problem(
                                "XML_SHAPE",
                                "节点存在重复字段或更深层的嵌套。",
                                "选择更具体的记录路径，或转换为 JSON。",
                            )
                        row[child.tag] = child.text
                    rows.append(row)
                if not rows or not any(rows):
                    raise Problem(
                        "XML_NODE",
                        "没有找到包含字段的记录。",
                        "请填写正确节点路径，例如 .//row。",
                    )
                d = pd.DataFrame(rows)
            else:
                d = pd.DataFrame({"message": s.splitlines()})
    except Problem:
        raise
    except (ParseError, DefusedXmlException, SyntaxError) as e:
        raise Problem(
            "XML",
            f"XML 结构或节点路径无效。位置 {getattr(e, 'position', '未知')}",
            "检查闭合标签、节点路径和实体声明。",
        )
    except Exception as e:
        raise Problem(
            "READ",
            f"无法解析 {fmt.upper()} 文件。",
            "请核对文件格式、完整性与读取选项，去除密码保护后重新导出。",
        ) from e
    if d.empty or d.isna().all().all():
        raise Problem(
            "EMPTY", "没有有效数据行。", "请在表头下添加数据，或检查首行表头设置。"
        )
    if len(d.columns) > 500:
        raise Problem("WIDTH", "字段超过 500 列。", "请按列拆分文件。")
    d.columns = names(d.columns, fix, notes)
    for k in d.select_dtypes(["object", "string", "category"]):
        a = (
            d[k]
            .astype(object)
            .map(
                lambda x: json.dumps(x, ensure_ascii=False, default=str)
                if isinstance(x, (list, dict, np.ndarray))
                else x
            )
            .astype("string")
        )
        whitespace = a.str.fullmatch(r"\s*", na=False)
        if whitespace.any():
            notes.append(
                f"「{k}」有 {int(whitespace.sum())} 个纯空白值。"
                + ("已置为空值。" if fix else "可将其标为缺失。")
            )
            if fix:
                a = a.mask(whitespace)
        d[k] = a
        if re.search("日期|时间|date|time", k, re.I) and a.notna().any():
            dt = pd.to_datetime(a, errors="coerce", format="mixed", utc=True)
            invalid = int((a.notna() & dt.isna()).sum())
            if not invalid:
                d[k] = dt.dt.tz_localize(None)
            elif dt.notna().any():
                notes.append(
                    f"「{k}」有 {invalid} 个日期无法识别，整列按文本保留。请统一日期格式。"
                )
    if d.isna().all().all():
        raise Problem("EMPTY", "全部单元格为空。", "请提供有效数据。")
    return d


def convert(d, types):
    if not isinstance(types, dict):
        raise Problem("TYPES", "字段映射格式错误。", "请传入字段名到类型的 JSON 对象。")
    for k, t in types.items():
        if k not in d or t not in ("数值", "时间", "文本", "地域", "类别"):
            raise Problem(
                "TYPES", f"字段「{k}」或目标类型无效。", "请检查原始表头及目标类型。"
            )
        if t in ("数值", "时间"):
            a = d[k]
            if t == "数值":
                converted = pd.to_numeric(a, errors="coerce")
            else:
                converted = pd.to_datetime(
                    a.astype("string"), errors="coerce", format="mixed", utc=True
                ).dt.tz_localize(None)
            bad = a.notna() & converted.isna()
            if bad.any():
                idx = np.flatnonzero(bad)[:3] + 1
                raise Problem(
                    "CONVERSION",
                    f"「{k}」中有 {bad.sum()} 个值无法转换为{t}，数据序号 {', '.join(map(str, idx))}。",
                    "请返回字段识别改为文本，或修正源文件后重试。",
                )
            d[k] = converted
        else:
            d[k] = d[k].astype("string")
    for k in d.select_dtypes("number"):
        if np.isinf(d[k]).any():
            raise Problem(
                "INFINITE", f"「{k}」存在无穷大。", "请替换异常数值或将该列改成文本。"
            )
    return d
