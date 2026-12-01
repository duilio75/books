const SITE_KEY = "6LdW3TsuAAAAAGogioRfUG60jRaDNq9qi7Xl1D4X";
const TOKEN_FIELD = "g-recaptcha-response";
const SCRIPT_URL = `https://www.google.com/recaptcha/enterprise.js?render=${SITE_KEY}`;

let scriptPromise = null;

// Injects the Google script once, the first time a page needs it. Resolves
// to true when grecaptcha is usable, false if the script could not load.
function loadScript() {
  if (!scriptPromise) {
    scriptPromise = new Promise((resolve) => {
      const script = document.createElement("script");
      script.src = SCRIPT_URL;
      script.async = true;
      script.onload = () => resolve(Boolean(window.grecaptcha?.enterprise));
      script.onerror = () => resolve(false);
      document.head.appendChild(script);
    });
  }
  return scriptPromise;
}

/**
 * Add the `js-recaptcha` class to a submit button to protect its form with
 * reCAPTCHA Enterprise. On click, a token is requested and placed in a hidden
 * `g-recaptcha-response` input, then the form is submitted. The Google script
 * is only loaded on pages that contain such a button.
 *
 *   <button type="submit" class="js-recaptcha" data-recaptcha-action="REGISTER">
 */
class Recaptcha {
  static selector() {
    return ".js-recaptcha";
  }

  constructor(btn) {
    this.btn = btn;
    this.form = btn.form;
    if (!this.form) return;
    this.action = btn.dataset.recaptchaAction || "SUBMIT";
    loadScript();
    btn.addEventListener("click", (e) => this.onClick(e));
  }

  async onClick(e) {
    e.preventDefault();
    if (this.btn.disabled) return;
    this.btn.disabled = true;

    // Script not loaded (blocked, offline): submit without a token and let
    // the server decide.
    if (!(await loadScript())) {
      this.btn.disabled = false;
      this.submit();
      return;
    }

    window.grecaptcha.enterprise.ready(async () => {
      try {
        const token = await window.grecaptcha.enterprise.execute(SITE_KEY, {
          action: this.action,
        });
        this.setToken(token);
      } catch (err) {
        window.console.error("reCAPTCHA failed", err);
      }
      this.btn.disabled = false;
      this.submit();
    });
  }

  setToken(token) {
    let input = this.form.querySelector(`input[name="${TOKEN_FIELD}"]`);
    if (!input) {
      input = document.createElement("input");
      input.type = "hidden";
      input.name = TOKEN_FIELD;
      this.form.appendChild(input);
    }
    input.value = token;
  }

  submit() {
    // requestSubmit keeps native validation and submit listeners, and does
    // not fire another click on the button.
    this.form.requestSubmit(this.btn);
  }
}

export default Recaptcha;
