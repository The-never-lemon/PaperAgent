/** 文件作用：配置聊天页面和系统设置页面之间的跳转规则。 */

import { createRouter, createWebHistory } from "vue-router";

import ChatView from "../views/ChatView.vue";

const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: "/",
      redirect: "/sessions",
    },
    {
      // 中文注释：对话式调研改造后，会话主界面从旧工作台换成聊天流 ChatView；
      // 路由名与 props 契约保持不变，App.vue 的侧边栏联动无需改动。
      path: "/sessions",
      name: "sessions",
      component: ChatView,
    },
    {
      path: "/settings",
      name: "settings",
      // 中文说明：进入设置页时再读取表单代码，首次打开研究工作台时少下载一部分脚本。
      component: () => import("../views/SystemSettingsView.vue"),
    },
  ],
});

export default router;
