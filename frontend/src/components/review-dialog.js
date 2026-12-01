import Dialog from "./dialog";

const REVIEWS_URL = "/api/books/reviews/";
// How many topic chips the dialog shows before collapsing into "+N".
const MAX_SUBJECTS_SHOWN = 5;

function getCookie(name) {
  const m = document.cookie.match("(^|;)\\s*" + name + "\\s*=\\s*([^;]+)");
  return m ? m.pop() : "";
}

// "Leave a Review" dialog. Any page that includes partials/review_dialog.html
// gets it: a button carrying data-book='{"volumeId":…,"title":…}' opens it,
// or call open(book) directly.
class ReviewDialog extends Dialog {
  static selector() {
    return "#review-dialog";
  }

  static trigger() {
    return "[data-book]";
  }

  constructor(el) {
    super(el);
    this.form = this.$("#rdlg-form");
    this.success = this.$("#rdlg-success");
    this.error = this.$("#rdlg-error");
    this.rating = this.$("#rdlg-rating");
    this.starButtons = this.$$("#star-row button");
    // Topics of the book being reviewed; an array, so it is kept here rather
    // than in a hidden input.
    this.subjects = [];

    this.form.addEventListener("submit", (e) => this.submit(e));

    // Fires on every close: ×, Cancel, Close, Esc or close().
    this.el.addEventListener("close", () => {
      //console.log("Review dialog closed");
    });

    this.starButtons.forEach((btn, i) => {
      btn.addEventListener("click", () => this.setStars(i + 1));
    });

    // Delegated so it also covers buttons rendered after page load, such as
    // the search results.
    document.addEventListener("click", (e) => {
      const btn = e.target.closest(ReviewDialog.trigger());
      if (!btn) return;
      this.open(JSON.parse(btn.dataset.book));
    });
  }

  // book: { volumeId, isbn, title, authors, coverUrl, description, publishedDate, subjects }
  open(book) {
    this.$("#rdlg-title").textContent = book.title || "";
    // Author and publication date on one line, e.g. "Jane Doe · 1991".
    this.$("#rdlg-author").textContent = [book.authors, book.publishedDate].filter(Boolean).join(" · ");

    const cover = this.$("#rdlg-cover");
    cover.src = book.coverUrl || "";
    cover.style.display = book.coverUrl ? "" : "none";

    this.$("#rdlg-volume-id").value = book.volumeId || "";
    this.$("#rdlg-isbn").value = book.isbn || "";
    this.$("#rdlg-book-title").value = book.title || "";
    this.$("#rdlg-book-author").value = book.authors || "";
    this.$("#rdlg-book-description").value = book.description || "";
    this.$("#rdlg-book-cover").value = book.coverUrl || "";
    this.$("#rdlg-book-published").value = book.publishedDate || "";
    this.subjects = Array.isArray(book.subjects) ? book.subjects : [];
    this.renderSubjects();
    this.$("#rdlg-text").value = "";

    this.error.textContent = "";
    this.success.classList.add("hidden");
    this.form.classList.remove("hidden");
    this.setStars(0);

    super.open();
  }

  // Shows the book's topics under the author: the first few as chips, then
  // "+N" for the rest (the full list is in the tooltip).
  renderSubjects() {
    const list = this.$("#rdlg-subjects");
    const chip = (text, colors) => {
      const li = document.createElement("li");
      li.className = "max-w-full truncate rounded-full px-2 py-0.5 text-[10px] font-medium " + colors;
      li.textContent = text;
      return li;
    };
    const chips = this.subjects.slice(0, MAX_SUBJECTS_SHOWN).map((s) => chip(s, "bg-blue-50 text-blue-700"));
    const more = this.subjects.length - MAX_SUBJECTS_SHOWN;
    if (more > 0) chips.push(chip("+" + more, "bg-gray-100 text-gray-500"));
    list.replaceChildren(...chips);
    list.title = this.subjects.join(", ");
    list.classList.toggle("hidden", !chips.length);
    list.classList.toggle("flex", chips.length > 0);
  }

  setStars(n) {
    this.rating.value = n;
    this.starButtons.forEach((btn, i) => {
      btn.textContent = i < n ? "★" : "☆";
      btn.classList.toggle("text-yellow-400", i < n);
      btn.classList.toggle("text-gray-300", i >= n);
    });
  }

  async submit(e) {
    e.preventDefault();
    const rating = parseInt(this.rating.value, 10);
    const reviewText = this.$("#rdlg-text").value.trim();
    if (!rating) { this.error.textContent = "Please select a rating."; return; }
    if (!reviewText) { this.error.textContent = "Please write a review."; return; }
    this.error.textContent = "";

    const payload = {
      volume_id: this.$("#rdlg-volume-id").value,
      isbn: this.$("#rdlg-isbn").value,
      title: this.$("#rdlg-book-title").value,
      author: this.$("#rdlg-book-author").value,
      cover_url: this.$("#rdlg-book-cover").value,
      description: this.$("#rdlg-book-description").value,
      published_date: this.$("#rdlg-book-published").value,
      subjects: this.subjects,
      rating: rating,
      review_text: reviewText,
    };

    try {
      const res = await fetch(REVIEWS_URL, {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRFToken": getCookie("csrftoken") },
        body: JSON.stringify(payload),
      });
      if (!res.ok) {
        const err = await res.json();
        this.error.textContent = JSON.stringify(err);
        return;
      }
      this.form.classList.add("hidden");
      this.success.classList.remove("hidden");

      // Let the page react, e.g. the search results add a "View Book" button
      // now the book exists. detail is the saved review, including _url_alias.
      const review = await res.json();
      document.dispatchEvent(new CustomEvent("review:created", { detail: review }));
    } catch (throwError) {
      console.error(throwError);
      this.error.textContent = "Network error. Please try again.";
    }
  }
}

export default ReviewDialog;
