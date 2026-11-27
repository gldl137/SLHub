// 词库文本解析：把「年级；X / 名称；Y / 词语：拼音：释义」这种纯文本转成结构化单元数组。
// 导出的文件就是这种格式（没有 JSON 大括号方括号），这里负责自动转换。
// 年级行、名称行各占一行（不能写在同一行）；标签后中文分号「；」和中文冒号「：」都认，
// 为兼容旧文件，半角冒号/分号、逗号、Tab 也都能识别。
// 词语行支持「词语：拼音/音标：释义」，拼音/音标和释义都可以省略（缺了就自动识别）。

/** 词库文件模板（导出模板 = 这份内容，也是给 AI 参考的格式示例）
 *  示例里每条都写全套「词语：拼音：释义」，让 AI 照着学完整格式 */
export const WORD_BANK_TEMPLATE = `年级；六年级上学期
名称；第一单元
蔚蓝：wèi lán：像晴朗天空那样的颜色
徘徊：pái huái：在一个地方来回地走

年级；六年级上学期
名称；第二单元
璀璨：cuǐ càn：形容珠玉等光彩鲜明
崎岖：qí qū：形容山路不平
`

/** 英语词库模板（格式与语文完全一致：词语：音标：中文释义，释义必须带词性缩写） */
export const WORD_BANK_TEMPLATE_EN = `年级；六年级上学期
名称；Unit 1
apple：/ˈæpl/：n.苹果
banana：/bəˈnɑːnə/：n.香蕉

年级；六年级上学期
名称；Unit 2
orange：/ˈɒrɪndʒ/：n.橙子
beautiful：/ˈbjuːtɪfl/：adj.美丽的
`

// 提示词正文（中文，两个科目共用），只有「拼音/音标」的称呼和示例模板随科目替换
function promptRules(pronLabel, extraRules = '') {
  return `请按下面的纯文本格式把我发给你所有的图片生成听写词库，只输出txt文本，不要 JSON、不要表格、不要额外说明。

格式规则：
1. 每个单元前先写两行：第一行「年级；年级名」，第二行「名称；卡片名」；年级和名称必须各占一行，不能写在同一行，标签后面用中文分号「；」；
2. 一行一个词语，各列之间用中文冒号「：」分隔，完整格式为「词语：${pronLabel}：释义」；
3. ${pronLabel}和释义都可以没有：没有${pronLabel}就省掉中间那一列，直接写「词语：释义」；只有${pronLabel}没有释义时写「词语：${pronLabel}」；不确定${pronLabel}时也可以留空（项目会自动生成或之后补全）；
4. 释义简短准确，内部可以用中文逗号；
5. 单元之间空一行；
6. 不要写菜单/科目，不要写编号、括号等多余符号。${extraRules ? `\n${extraRules}` : ''}

格式示例：`
}

function buildPrompt(pronLabel, template, needText, extraRules = '') {
  return `${promptRules(pronLabel, extraRules)}
${template}
${needText}`
}

/** 给 AI 的提示词（语文：示例里是中文词语 + 拼音） */
export const WORD_BANK_PROMPT = buildPrompt(
  '拼音',
  WORD_BANK_TEMPLATE,
  '需要生成：年级「六年级上学期」，单元「第一单元」到「第四单元」。',
)

// 英语专用规则：释义必须带词性缩写（与前端示例、后端 AI 翻译保持一致）
const EN_POS_RULE =
  '7. 每个单词的释义必须以词性缩写开头：n.（名词）/ v.（动词）/ adj.（形容词）/ adv.（副词）/ prep.（介词）/ pron.（代词）/ conj.（连词）/ num.（数词）/ int.（感叹词），如「n.苹果」「adj.美丽的」「v.跑；奔跑」；短语没有单一词性时用 phr.；释义不可省略（只写单词时项目无法得知词性）；'

/** 给 AI 的提示词（英语：说明文字仍是中文，只有示例里的词语是英文单词 + 音标） */
export const WORD_BANK_PROMPT_EN = buildPrompt(
  '音标',
  WORD_BANK_TEMPLATE_EN,
  '需要生成：年级「六年级上学期」，单元「Unit 1」到「Unit 4」，每个单词的释义都要带词性缩写（如 n.苹果、adj.美丽的）。',
  EN_POS_RULE,
)

// 单元头：年级 / 名称各占一行；标签后「；」「：」都认（旧文件半角也兼容）
const HEADER_RE = /^(年级|名称|单元|卡片)\s*[:：;；]\s*(.+)$/
// 兜底：万一把年级和名称写在同一行，这里按分号切开，仍能正常导入
const HEADER_SPLIT_RE = /\s*[；;]\s*(?=(?:年级|名称|单元|卡片)\s*[:：;；])/
const CJK_RE = /[\u3400-\u9fff]/
// 词语行分隔符优先级：中文冒号 > 分号/Tab > 逗号（后者只用于兼容旧文件）
const COLON_RE = /[：:]/
const SEMI_RE = /[;；\t]/
const COMMA_RE = /[,，]/

/**
 * 拆分「词语：拼音：释义」这一行（拼音/音标、释义都可以为空）。
 * 优先中文冒号，其次分号/Tab，最后逗号（兼容旧文件）——这样释义里的中文逗号不会被切开。
 * 返回 { word, second?, third?, sep }，third 为剩余全部内容，sep 为实际使用的分隔符。
 */
function splitRow(line) {
  const re = COLON_RE.test(line) ? COLON_RE : (SEMI_RE.test(line) ? SEMI_RE : COMMA_RE)
  const i1 = line.search(re)
  if (i1 < 0) return { word: line.trim() }
  const word = line.slice(0, i1).trim()
  const rest = line.slice(i1 + 1)
  const i2 = rest.search(re)
  if (i2 < 0) return { word, second: rest.trim(), sep: line[i1] }
  return {
    word,
    second: rest.slice(0, i2).trim(),
    third: rest.slice(i2 + 1).trim(),
    sep: line[i1],
  }
}

/**
 * 解析词库文本。词语行格式为「词语：拼音/音标：释义」，三列都可缺失：
 *   蔚蓝：wèi lán：像晴朗天空那样的颜色   全有
 *   徘徊：在一个地方来回地走              没有拼音/音标
 *   璀璨：cuǐ càn                        只有拼音/音标
 *   崎岖                                  只有词语
 * @param {string} text 文件内容
 * @param {'chinese'|'english'} subject 科目（决定第二列是拼音还是音标）
 * @returns {{units: Array<{grade: string, unit: string, words: Array}>, orphanWords: Array, hasHeader: boolean}}
 */
export function parseWordbankText(text, subject = 'chinese') {
  const pronKey = subject === 'english' ? 'phonetic' : 'pinyin'
  const units = []
  const orphanWords = []
  let cur = null
  let hasHeader = false

  const lines = String(text || '').split(/\r?\n/)
  for (const raw of lines) {
    const line = raw.trim()
    if (!line || line.startsWith('#') || line.startsWith('//')) continue

    // 单元头：年级 / 名称各占一行；万一写在同一行（「年级；X；名称；Y」）也按分号切开兜底
    let isHeader = false
    for (const part of line.split(HEADER_SPLIT_RE)) {
      const header = part.match(HEADER_RE)
      if (!header) continue
      isHeader = true
      hasHeader = true
      const value = header[2].trim()
      if (header[1] === '年级') {
        // 年级：开启新单元块；若当前块只有年级（名称写在前面），直接补上年级
        if (cur && !cur.unit && !cur.words.length) cur.grade = value
        else {
          cur = { grade: value, unit: '', words: [] }
          units.push(cur)
        }
      } else {
        // 名称：若当前块已有名称，则视为同年级下的下一个卡片
        if (!cur || cur.unit) {
          cur = { grade: cur ? cur.grade : '', unit: '', words: [] }
          units.push(cur)
        }
        cur.unit = value
      }
    }
    if (isHeader) continue

    const { word, second = '', third = '', sep = '，' } = splitRow(line)
    if (!word) continue

    const entry = { word }
    if (third) {
      // 三列（旧格式：词语; 拼音; 释义）。若第二列是中文，说明是「释义里带逗号」被拆开，拼回去
      if (CJK_RE.test(second)) entry.translation = `${second}${sep}${third}`
      else {
        if (second) entry[pronKey] = second
        entry.translation = third
      }
    } else if (second) {
      // 两列：中文是释义，拉丁字母是拼音/音标（旧文件兼容）
      if (CJK_RE.test(second)) entry.translation = second
      else entry[pronKey] = second
    }

    if (cur) cur.words.push(entry)
    else orphanWords.push(entry)
  }

  return { units: units.filter((u) => u.words.length), orphanWords, hasHeader }
}

/**
 * 词库去重：同一单元内重复的词语只保留第一条；同一年级里跨单元重复的也跳过
 * （同一批文件里一个词只导入第一次出现的那条）。不同年级的同一个词各自保留。
 * 去重后没有词语的单元直接丢弃，避免建出空卡片。
 * @returns {{units: Array, removed: number}} removed = 被跳过的重复词语数量
 */
export function dedupeUnitsWords(units) {
  const seenByGrade = new Map()
  let removed = 0
  const out = []
  for (const u of units || []) {
    const grade = String(u?.grade || '').trim()
    let seen = seenByGrade.get(grade)
    if (!seen) {
      seen = new Set()
      seenByGrade.set(grade, seen)
    }
    const words = []
    for (const w of u?.words || []) {
      const text = typeof w === 'string' ? w.trim() : String(w?.word || '').trim()
      if (!text || seen.has(text)) {
        removed += 1
        continue
      }
      seen.add(text)
      words.push(w)
    }
    if (words.length) out.push({ ...u, words })
  }
  return { units: out, removed }
}

/* ------------------------------------------------------------------------- */
/* 添加词语 / 单词：输入框解析                                      */
/* 格式与词库导入完全一致（「词语：拼音：释义」），但不需要「年级；」「名称；」  */
/* 头两行——添加弹窗里的年级和名称是手动选择/填写的，文本里写了也会被自动忽略  */
/* ------------------------------------------------------------------------- */

/**
 * 解析「添加词语 / 添加单词」输入框的文本，格式与词库导入的词语行完全一致。
 *   蔚蓝：wèi lán：像晴朗天空那样的颜色   三列全有
 *   徘徊：在一个地方来回地走              只有释义（两列，中文自动识别为释义）
 *   璀璨：cuǐ càn                        只有拼音/音标
 *   崎岖                                  只有词语
 * 没有列分隔符的行仍按顿号/逗号切分成多个词语（空格保留在词内）。
 * 「年级；X」「名称；Y」这类单元头在添加场景直接忽略。
 * @param {string} text 输入框文本
 * @param {'chinese'|'english'} subject 科目（决定第二列是拼音还是音标）
 * @returns {Array<{word: string, pinyin?: string, phonetic?: string, translation?: string}>}
 */
export function parseWordLines(text, subject = 'chinese') {
  const pronKey = subject === 'english' ? 'phonetic' : 'pinyin'
  const out = []
  const pushRow = (line) => {
    const { word, second = '', third = '', sep = '，' } = splitRow(line)
    if (!word) return
    const entry = { word }
    if (third) {
      if (CJK_RE.test(second)) entry.translation = `${second}${sep}${third}`
      else {
        if (second) entry[pronKey] = second
        entry.translation = third
      }
    } else if (second) {
      if (CJK_RE.test(second)) entry.translation = second
      else entry[pronKey] = second
    }
    out.push(entry)
  }
  for (const raw of String(text || '').split(/\r?\n/)) {
    const line = raw.trim()
    if (!line || line.startsWith('#') || line.startsWith('//')) continue
    if (HEADER_RE.test(line)) continue
    // 有列分隔符：整行是一条（避免释义/拼音里的标点被切碎）
    if (COLON_RE.test(line) || SEMI_RE.test(line)) {
      pushRow(line)
      continue
    }
    for (const seg of line.split(/[、，,]+/).map((s) => s.trim()).filter(Boolean)) pushRow(seg)
  }
  return out
}

/**
 * 解析「添加」输入框文本，同时提取可选的单元头（年级；/名称；）。
 * 用于「直接粘贴整份导入模板」的场景：年级/名称自动填进表单，词语照常解析。
 * @returns {{grade: string, unit: string, words: Array}}
 */
export function parseWordbankInput(text, subject = 'chinese') {
  let grade = ''
  let unit = ''
  const rest = []
  for (const raw of String(text || '').split(/\r?\n/)) {
    for (const part of raw.trim().split(HEADER_SPLIT_RE)) {
      const header = part.match(HEADER_RE)
      if (!header) {
        if (part.trim()) rest.push(part)
        continue
      }
      const value = header[2].trim()
      if (header[1] === '年级') {
        if (!grade) grade = value
      } else if (!unit) {
        unit = value
      }
    }
  }
  return { grade, unit, words: parseWordLines(rest.join('\n'), subject) }
}

/**
 * 把结构化行格式化为输入框文本（与导入模板同格式）。
 * @param {Array<object|string>} list
 * @param {'chinese'|'english'} subject
 */
export function formatWordLines(list, subject = 'chinese') {
  const pronKey = subject === 'english' ? 'phonetic' : 'pinyin'
  return (list || [])
    .map((item) => {
      if (typeof item === 'string') return item.trim()
      const word = String(item?.word || '').trim()
      if (!word) return ''
      const pron = String(item?.[pronKey] || '').trim()
      const trans = String(item?.translation || '').trim()
      if (pron && trans) return `${word}：${pron}：${trans}`
      if (pron) return `${word}：${pron}`
      if (trans) return `${word}：${trans}`
      return word
    })
    .filter(Boolean)
    .join('\n')
}

/** 合并两组词语行：按词语去重保序（先出现的保留其拼音/释义）。 */
export function mergeWordRows(rowsA, rowsB) {
  const merged = []
  const seen = new Set()
  for (const item of [...(rowsA || []), ...(rowsB || [])]) {
    const word = String((typeof item === 'string' ? item : item?.word) || '').trim()
    if (!word || seen.has(word)) continue
    seen.add(word)
    merged.push(typeof item === 'string' ? { word } : { ...item, word })
  }
  return merged
}

/**
 * 把 OCR 接口返回结果归一化成结构化词语行。
 * 后端新版本返回 { words: [...], lines: [{word, pinyin|phonetic, translation}] }，
 * 老版本只有 words（纯词数组），这里都兼容。
 * @param {{words?: string[], lines?: Array}} res OCR 接口响应
 * @param {'chinese'|'english'} subject
 */
export function ocrResultToRows(res, subject = 'chinese') {
  const lines = Array.isArray(res?.lines) ? res.lines : []
  if (lines.length) {
    return lines
      .map((x) => (typeof x === 'string' ? parseWordLines(x, subject)[0] : x))
      .filter((x) => x && String(x.word || '').trim())
  }
  return parseWordLines((res?.words || []).join('\n'), subject)
}

/**
 * 兼容读取旧版 JSON 文件（[{"grade","unit","words"}] 或 {"units":[...]}）。
 * @returns {Array|null} 结构化单元数组；不是该结构返回 null
 */
export function parseWordbankJson(text) {
  let data
  try {
    data = JSON.parse(text)
  } catch {
    return null
  }
  const list = Array.isArray(data) ? data : (Array.isArray(data?.units) ? data.units : null)
  if (!list || !list.length) return null
  const isUnitEntry = (x) => !!x && typeof x === 'object' && ('grade' in x || 'unit' in x || 'words' in x)
  if (!list.every(isUnitEntry)) return null
  return list.map((item, i) => {
    const grade = String(item.grade || '').trim()
    const unit = String(item.unit || item.name || '').trim()
    if (!grade) throw new Error(`第 ${i + 1} 项缺少 grade（年级名）`)
    if (!unit) throw new Error(`第 ${i + 1} 项缺少 unit（卡片名）`)
    if (!Array.isArray(item.words)) throw new Error(`第 ${i + 1} 项缺少 words 数组`)
    return { grade, unit, words: item.words }
  })
}
