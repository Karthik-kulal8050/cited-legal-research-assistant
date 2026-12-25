const API = "";
let token = sessionStorage.getItem("access_token");
let currentThreadId = null;

async function apiRequest(endpoint, method = "GET", body = null) {
    const headers = {};

    if (token) {
        headers["Authorization"] = `Bearer ${token}`;
    }

    if (body !== null) {
        headers["Content-Type"] = "application/json";
    }

    const response = await fetch(API + endpoint, {
        method,
        headers,
        body: body !== null ? JSON.stringify(body) : null
    });

    const data = await response.json().catch(() => ({}));

    if (!response.ok) {
        throw new Error(data.detail || `Request failed: ${response.status}`);
    }

    return data;
}

function escapeHTML(value) {
    return String(value ?? "").replace(/[&<>"']/g, char => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#39;"
    })[char]);
}

function setMessage(elementId, message, type = "") {
    const element = document.getElementById(elementId);
    element.textContent = message;
    element.className = `message ${type}`;
}

async function login() {
    const email = document.getElementById("login-email").value.trim();
    const password = document.getElementById("login-password").value;

    if (!email || !password) {
        setMessage("login-message", "Enter your email and password.", "error");
        return;
    }

    try {
        const result = await apiRequest("/api/auth/login", "POST", {
            email,
            password
        });

        token = result.access_token;
        sessionStorage.setItem("access_token", token);

        await loadProfile();

        document.getElementById("login-view").classList.add("hidden");
        document.getElementById("research-view").classList.remove("hidden");

        setMessage("login-message", "");
    } catch (error) {
        setMessage("login-message", error.message, "error");
    }
}

async function loadProfile() {
    const user = await apiRequest("/api/auth/me");

    document.getElementById("user-email").textContent = user.email;
    document.getElementById("user-avatar").textContent =
        user.email.charAt(0).toUpperCase();
}

function logout() {
    sessionStorage.removeItem("access_token");
    token = null;
    currentThreadId = null;
    location.reload();
}

function showView(viewName, button = null) {
    document.querySelectorAll(".view").forEach(view => {
        view.classList.add("hidden");
    });

    document.getElementById(`${viewName}-view`).classList.remove("hidden");
    document.getElementById("login-view").classList.add("hidden");

    document.getElementById("page-title").textContent = {
        research: "Legal Research",
        threads: "Research Threads",
        library: "Document Library",
        usage: "Usage & Logs"
    }[viewName] || "Dashboard";

    document.querySelectorAll(".nav-item").forEach(item => {
        item.classList.remove("active");
    });

    if (button) button.classList.add("active");

    if (viewName === "threads") loadThreads();
    if (viewName === "usage") loadUsage();
    if (viewName === "library") loadDocuments();
}

function newResearch() {
    currentThreadId = null;
    document.getElementById("thread-id").value = "";
    document.getElementById("question").value = "";
    document.getElementById("answer-area").classList.add("hidden");
    showView("research");
}

async function createThread() {
    const title = prompt("Enter a research thread title:");

    if (!title || !title.trim()) return;

    try {
        const thread = await apiRequest("/api/threads", "POST", {
            title: title.trim(),
            description: "Legal research matter"
        });

        currentThreadId = thread.id;
        document.getElementById("thread-id").value = thread.id;

        alert(`Research thread created. ID: ${thread.id}`);
        await loadThreads();
    } catch (error) {
        alert(error.message);
    }
}

async function loadThreads() {
    const container = document.getElementById("threads-list");
    container.innerHTML = "<p>Loading research threads...</p>";

    try {
        const threads = await apiRequest("/api/threads");

        if (!threads.length) {
            container.innerHTML = "<p>No research threads found. Create your first thread.</p>";
            return;
        }

        container.innerHTML = threads.map(thread => `
            <div class="data-card">
                <h3>${escapeHTML(thread.title)}</h3>
                <p>${escapeHTML(thread.description || "No description")}</p>
                <p>Thread ID: ${thread.id}</p>
                <button class="secondary-btn"
                    onclick="selectThread(${Number(thread.id)})">
                    Open research
                </button>
            </div>
        `).join("");
    } catch (error) {
        container.innerHTML = `<p class="error">${escapeHTML(error.message)}</p>`;
    }
}

function selectThread(id) {
    currentThreadId = id;
    document.getElementById("thread-id").value = id;
    showView("research");
    document.getElementById("answer-area").classList.add("hidden");
}

async function askQuestion() {
    const threadId = Number(document.getElementById("thread-id").value);
    const question = document.getElementById("question").value.trim();
    const answerArea = document.getElementById("answer-area");

    if (!threadId || !question) {
        alert("Enter a valid research thread ID and question.");
        return;
    }

    const button = document.querySelector("#research-view .research-actions button");
    button.disabled = true;
    button.textContent = "Researching...";

    answerArea.classList.remove("hidden");
    answerArea.textContent = "Searching legal provisions and generating your answer...";

    try {
        const result = await apiRequest("/api/ask", "POST", {
            thread_id: threadId,
            question
        });

        const answer = result.answer || result.response || "No answer returned.";
        const citations = result.citations || [];

        answerArea.innerHTML = `
            <h3>Research result</h3>
            <div class="answer-text">${marked.parse(answer)}</div>
            <h3 style="margin-top:25px">Supporting legal provisions</h3>
            ${citations.length ? citations.map(citation => {
                const source = citation.source_url || "";
                const safeSource = /^https?:\/\//i.test(source)
                    ? escapeHTML(source)
                    : "";

                return `
                    <div class="citation">
                        <strong>${escapeHTML(citation.document_title || "")}</strong>
                        <p>Section / Rule: ${escapeHTML(citation.section_number || "")}</p>
                        <p>${escapeHTML(citation.section_heading || "")}</p>
                        <p>${escapeHTML(citation.excerpt || citation.preview || citation.supporting_text || "")}</p>
                        ${safeSource ? `<p><a href="${safeSource}" target="_blank" rel="noopener noreferrer">View source document</a></p>` : ""}
                    </div>
                `;
            }).join("") : "<p>No citations were returned with this response. Check the saved research thread for citation details.</p>"}
        `;

    } catch (error) {
        answerArea.innerHTML = `<p class="error">${escapeHTML(error.message)}</p>`;
    } finally {
        button.disabled = false;
        button.textContent = "Research question →";
    }
}

async function loadUsage() {
    const container = document.getElementById("usage-list");
    container.innerHTML = "<p>Loading usage logs...</p>";

    try {
        const logs = await apiRequest("/api/usage-logs");

        if (!logs.length) {
            container.innerHTML = "<p>No usage records found.</p>";
            return;
        }

        container.innerHTML = logs.map(log => `
            <div class="data-card">
                <h3>${escapeHTML(log.operation)}</h3>
                <p>Model: ${escapeHTML(log.model_name)}</p>
                <p>Provider: ${escapeHTML(log.provider)}</p>
                <p>Latency: ${escapeHTML(log.latency_ms)} ms</p>
                <p>Status: ${escapeHTML(log.status)}</p>
                <p>Date: ${escapeHTML(log.created_at)}</p>
            </div>
        `).join("");
    } catch (error) {
        container.innerHTML = `<p class="error">${escapeHTML(error.message)}</p>`;
    }
}

async function initializeApp() {
    if (!token) {
        document.getElementById("login-view").classList.remove("hidden");
        return;
    }

    try {
        await loadProfile();
        document.getElementById("login-view").classList.add("hidden");
        showView("research");
    } catch {
        logout();
    }
}

async function loadDocuments() {
    const container = document.getElementById("documents-list");
    const sectionsContainer = document.getElementById("sections-list");

    container.innerHTML = "<p>Loading legal documents...</p>";
    sectionsContainer.innerHTML = "";

    try {
        const documents = await apiRequest("/api/documents");

        container.innerHTML = documents.map(doc => `
            <div class="data-card">
                <h3>${escapeHTML(doc.title)}</h3>
                <p>Type: ${escapeHTML(doc.document_type)}</p>
                <p>Sections: ${Number(doc.section_count)}</p>
                <p>
                    Source:
                    ${doc.is_official_source
                        ? '<span class="success">Official source</span>'
                        : '<span class="error">Third-party hosted source</span>'}
                </p>
                <p>${escapeHTML(doc.legal_status_note || "")}</p>
                <button class="primary-btn"
                    onclick="loadDocumentSections(${Number(doc.id)}, '${escapeHTML(doc.title).replace(/'/g, '&#39;')}')">
                    Browse provisions →
                </button>
            </div>
        `).join("");
    } catch (error) {
        container.innerHTML =
            `<p class="error">${escapeHTML(error.message)}</p>`;
    }
}

async function loadDocumentSections(documentId, documentTitle) {
    const container = document.getElementById("sections-list");

    container.innerHTML = "<p>Loading provisions...</p>";

    try {
        const sections = await apiRequest(
            `/api/documents/${documentId}/sections`
        );

        container.innerHTML = `
            <h2 style="margin:25px 0 12px">${escapeHTML(documentTitle)}</h2>
            <div class="data-list">
                ${sections.map(section => `
                    <div class="data-card">
                        <h3>Section ${escapeHTML(section.section_number)}</h3>
                        <p>${escapeHTML(section.heading || "No heading available")}</p>
                        <p>Page: ${escapeHTML(section.page_number ?? "Not available")}</p>
                        <button class="secondary-btn"
                            onclick="loadSectionDetails(${Number(section.id)})">
                            Read provision
                        </button>
                    </div>
                `).join("")}
            </div>
        `;
    } catch (error) {
        container.innerHTML =
            `<p class="error">${escapeHTML(error.message)}</p>`;
    }
}

async function loadSectionDetails(sectionId) {
    const container = document.getElementById("sections-list");

    try {
        const cleanContent = section.content
            .replace(/&#x20;|&#160;|&nbsp;/gi, " ")
            .replace(/\s+/g, " ")
            .trim();

        const sourceUrl = /^https?:\/\//i.test(section.source_url || "")
            ? section.source_url
            : "#";

        container.innerHTML = `
            <div class="data-card section-detail">
                <button class="secondary-btn" onclick="loadDocumentSections(${Number(section.document_id)}, '${escapeHTML(section.document_title).replace(/'/g, '&#39;')}')">
                    ← Back to provisions
                </button>

                <h2 style="margin:20px 0 8px">
                    Section ${escapeHTML(section.section_number)}
                </h2>

                <h3>${escapeHTML(section.heading || "")}</h3>

                <p class="muted">
                    ${escapeHTML(section.document_title)}
                </p>

                <p style="margin-top:18px; white-space:normal; line-height:1.7">
                    ${escapeHTML(cleanContent)}
                </p>

                <p style="margin-top:18px">
                    <a href="${escapeHTML(sourceUrl)}"
                    target="_blank" rel="noopener noreferrer">
                    Open original source
                    </a>
                </p>

                ${section.legal_status_note ? `
                    <p class="muted" style="margin-top:15px">
                        ${escapeHTML(section.legal_status_note)}
                    </p>
                ` : ""}
            </div>
        `;
    } catch (error) {
        container.innerHTML =
            `<p class="error">${escapeHTML(error.message)}</p>`;
    }
}


document.addEventListener("DOMContentLoaded", initializeApp);

