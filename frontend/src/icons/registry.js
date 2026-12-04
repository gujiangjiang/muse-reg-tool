import { defineComponent, h } from 'vue'
import AppIcon from '@/components/AppIcon.vue'
import { ICON_PATHS } from './paths'

export const icons = Object.fromEntries(Object.keys(ICON_PATHS).map((name) => [
  name,
  defineComponent({
    name: `${name}Icon`,
    setup: () => () => h(AppIcon, { name }),
  }),
]))

export const {
  ArrowDown, ArrowRight, Bell, CircleCheck, CircleClose, Close, Connection,
  CopyDocument, Delete, Document, Download, Expand, Files, Fold, InfoFilled,
  Iphone, Link, Loading, MagicStick, Menu, Message, Moon, Odometer, Platform,
  Present, QuestionFilled, Refresh, Search, Select, Share, Sunny, Ticket,
  Upload, User, VideoPlay, Warning,
} = icons
