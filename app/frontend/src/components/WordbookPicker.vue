<template>
  <el-dialog
    v-model="visible"
    width="440px"
    align-center
    append-to-body
    :show-close="false"
    class="wb-picker glass-dialog"
    modal-class="wb-picker-overlay glass-overlay"
  >
    <template #header>
      <div class="wb-picker-header">
        <span>加入单词本</span>
        <el-button type="primary" plain size="small" @click="visible = false">完成</el-button>
      </div>
    </template>

    <div class="wb-picker-word">
      <strong>{{ word?.word || '当前词语' }}</strong>
      <span>{{ word?.translation || word?.phonetic || word?.pinyin || '' }}</span>
    </div>

    <div v-if="!wordbooks.length" class="wb-picker-empty">还没有单词本，在下面新建一个吧</div>
    <ul v-else class="wb-picker-list">
      <li
        v-for="book in wordbooks"
        :key="book.id"
        class="wb-picker-item"
        :class="{ 'is-selected': selected.has(book.id) }"
        @click="toggleBook(book)"
      >
        <el-icon class="wb-picker-check">
          <Check v-if="selected.has(book.id)" />
        </el-icon>
        <span class="wb-picker-name">{{ book.name }}</span>
        <span class="wb-picker-count">{{ book.item_count }} 词</span>
      </li>
    </ul>

    <div class="wb-picker-create">
      <el-input
        v-model="newName"
        placeholder="新单词本名称"
        maxlength="40"
        clearable
        @keyup.enter="createBook"
      />
      <el-tooltip content="新建并加入" placement="top">
        <el-button class="wb-picker-add" :icon="Plus" :loading="creating" @click="createBook" />
      </el-tooltip>
    </div>
  </el-dialog>
</template>

<script setup>
import { ref, computed, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { Check, Plus } from '@element-plus/icons-vue'
import {
  wordbooks,
  refreshWordbooks,
  checkWordbooks,
  createWordbook,
  toggleWordbookItem,
} from '@/utils/wordbook-store'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  word: { type: Object, default: null },
})
const emit = defineEmits(['update:modelValue'])

const visible = computed({
  get: () => props.modelValue,
  set: (v) => emit('update:modelValue', v),
})

const selected = ref(new Set())
const newName = ref('')
const creating = ref(false)

watch(
  () => props.modelValue,
  async (open) => {
    if (!open) return
    newName.value = ''
    await refreshWordbooks()
    const ids = await checkWordbooks(props.word)
    selected.value = new Set(ids)
  }
)

async function toggleBook(book) {
  if (!props.word) return
  const was = selected.value.has(book.id)
  const next = new Set(selected.value)
  if (was) next.delete(book.id)
  else next.add(book.id)
  selected.value = next
  try {
    await toggleWordbookItem(book.id, props.word, !was)
    ElMessage.success(was ? `已从「${book.name}」移出` : `已加入「${book.name}」`)
  } catch (e) {
    const revert = new Set(selected.value)
    if (was) revert.add(book.id)
    else revert.delete(book.id)
    selected.value = revert
    ElMessage.error('操作失败，请重试')
  }
}

async function createBook() {
  const name = newName.value.trim()
  if (!name) {
    ElMessage.warning('请输入单词本名称')
    return
  }
  if (!props.word) return
  creating.value = true
  try {
    const id = await createWordbook(name)
    await toggleWordbookItem(id, props.word, true)
    selected.value = new Set([...selected.value, id])
    newName.value = ''
    ElMessage.success('已新建并加入单词本')
  } catch (e) {
    ElMessage.error('创建失败，请重试')
  } finally {
    creating.value = false
  }
}
</script>

<style>
/* 弹窗 append-to-body，样式需全局 */
.wb-picker .wb-picker-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  width: 100%;
  gap: 12px;
}
.wb-picker .wb-picker-header > span {
  color: var(--text);
  font-size: 18px;
  font-weight: 700;
}
.wb-picker .wb-picker-word {
  display: flex;
  align-items: baseline;
  gap: 10px;
  padding: 10px 12px;
  margin-bottom: 12px;
  border-radius: 12px;
  background: var(--brand-soft, rgba(59, 108, 255, 0.1));
}
.wb-picker .wb-picker-word strong {
  min-width: 0;
  color: var(--text);
  font-size: 16px;
  word-break: break-word;
}
.wb-picker .wb-picker-word span {
  min-width: 0;
  color: var(--text-secondary);
  font-size: 13px;
  word-break: break-word;
}
.wb-picker .wb-picker-empty {
  padding: 20px 0;
  text-align: center;
  color: var(--text-secondary);
  font-size: 13px;
}
.wb-picker .wb-picker-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  gap: 6px;
  max-height: 280px;
  overflow-y: auto;
}
.wb-picker .wb-picker-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 9px 12px;
  border-radius: 12px;
  border: 1px solid var(--border);
  background: var(--surface);
  cursor: pointer;
  transition: border-color 0.15s ease, background 0.15s ease;
}
.wb-picker .wb-picker-item:hover {
  border-color: var(--brand);
}
.wb-picker .wb-picker-item.is-selected {
  border-color: var(--brand);
  background: var(--brand-soft, rgba(59, 108, 255, 0.1));
}
.wb-picker .wb-picker-check {
  width: 18px;
  height: 18px;
  flex: none;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border: 1px solid var(--border);
  border-radius: 50%;
  color: #fff;
}
.wb-picker .wb-picker-item.is-selected .wb-picker-check {
  background: var(--brand);
  border-color: var(--brand);
}
.wb-picker .wb-picker-name {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--text);
}
.wb-picker .wb-picker-count {
  flex: none;
  font-size: 12px;
  color: var(--text-secondary);
}
.wb-picker .wb-picker-create {
  display: flex;
  gap: 8px;
  margin-top: 14px;
}
.wb-picker .wb-picker-add {
  flex: none;
  width: 40px;
  height: 32px;
  padding: 0;
}
@media (max-width: 768px) {
  .wb-picker {
    width: calc(100% - 24px) !important;
    max-width: 440px;
  }
  .wb-picker .el-dialog__body {
    max-height: calc(100vh - 150px);
    overflow-y: auto;
    padding-top: 0;
  }
  .wb-picker .wb-picker-word {
    flex-wrap: wrap;
  }
  .wb-picker .wb-picker-word span {
    flex-basis: 100%;
  }
  .wb-picker .wb-picker-list {
    max-height: 40vh;
  }
  .wb-picker .wb-picker-item {
    min-height: 44px;
  }
}
</style>
