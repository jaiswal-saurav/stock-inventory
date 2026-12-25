import { defineStore } from "pinia";
import axios from "axios";

export const authStore = defineStore("auth", {
  state: () => ({
    session: {
      user_id: "",
      email: "",
      first_name: "",
      last_name: "",
      privilege: "",
      is_first_login: "",
      is_active: "",
      last_login: "",
    },
  }),
  getters: {},

  actions: {
    setLoginSession(data) {
      this.session.user_id = data.user_id;
      this.session.email = data.email;
      this.session.first_name = data.first_name;
      this.session.last_name = data.last_name;
      this.session.privilege = data.privilege;
      this.session.is_first_login = data.is_first_login;
      this.session.is_active = data.is_active;
      this.session.last_login = data.last_login;
    },
    destroyLoginSession() {
      this.session.user_id = "";
      this.session.email = "";
      this.session.first_name = "";
      this.session.last_name = "";
      this.session.privilege = "";
      this.session.is_first_login = "";
      this.session.is_active = "";
      this.session.last_login = "";
    },
  },
});
