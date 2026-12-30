export const NETWORK_ERROR = "Нет соединения с сервером. Проверьте интернет и попробуйте ещё раз.";
export const RATE_LIMIT_ERROR = "Слишком много запросов. Подождите немного и попробуйте снова.";
export const SERVER_ERROR = "Сервер временно недоступен. Попробуйте позже.";

export function statusMessage(status) {
  if (status === 429) {
    return RATE_LIMIT_ERROR;
  }
  if (status >= 500) {
    return SERVER_ERROR;
  }
  return "";
}

export function detailFrom(response) {
  var known = statusMessage(response.status);
  if (known) {
    return Promise.resolve(known);
  }
  return response.json().then(
    function (data) {
      return (data && data.detail) || "Не удалось выполнить действие.";
    },
    function () {
      return "Не удалось выполнить действие.";
    }
  );
}
