import { authStore } from "../stores/auth.js";
import { axiosInstance } from "../boot/axios.js";

export const sessionGuard = (to, from, next) => {
  const store = authStore();
  
  let publicPages = ["/login"];

  if (publicPages.includes(to.path)) {
    axiosInstance
      .get("/get_authenticated_user_information/", { withCredentials: true })
      .then((response) => {
        if (response.data.ok) {
          store.setLoginSession(response.data.data);
          next("/");
        } else {
          next();
        }
      })
      .catch((error) => {
        console.error("Error fetching user information:", error);
        next();
      });
  } else {
    axiosInstance
      .get("/get_authenticated_user_information/", { withCredentials: true })
      .then((response) => {
        if (response.data.ok) {
          store.setLoginSession(response.data.data);
          next();
        } else {
          next("/login");
        }
      })
      .catch((error) => {
        console.error("Error fetching user information:", error);
        next("/login");
      });
  }
};
