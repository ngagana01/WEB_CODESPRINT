let role = "";
let token = "";
let branches = [];
let facultyBranches = [];

const $ = (id) => document.getElementById(id);
const sections = ["landing", "login", "studentSetup", "facultySetup", "studentDash", "facultyDash", "inchargeDash"];

function show(id) {
  sections.forEach((s) => $(s).classList.add("hidden"));
  $(id).classList.remove("hidden");
}

function toast(msg) { alert(msg); }

async function api(path, method = "GET", body = null) {
  const res = await fetch(path, {
    method,
    headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}) },
    body: body ? JSON.stringify(body) : null,
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || "Request failed");
  return data;
}

async function initMeta() {
  const data = await api("/api/meta/branches");
  branches = data.branches;
  facultyBranches = data.faculty_branches;
}

function goLanding() {
  role = "";
  token = "";
  show("landing");
}

function openLogin(type) {
  role = type;
  $("studentFields").classList.add("hidden");
  $("facultyFields").classList.add("hidden");
  $("inchargeFields").classList.add("hidden");
  if (type === "student") {
    $("loginTitle").textContent = "Student Login";
    $("studentFields").classList.remove("hidden");
  } else if (type === "faculty") {
    $("loginTitle").textContent = "Faculty Login";
    $("facultyFields").classList.remove("hidden");
  } else {
    $("loginTitle").textContent = "Department Incharge Login";
    $("inchargeFields").classList.remove("hidden");
  }
  show("login");
}

$("loginForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const password = $("password").value;
    let resp;
    if (role === "student") {
      resp = await api("/api/auth/student-login", "POST", { usn: $("usn").value, password });
      token = resp.token;
      if (resp.setup_complete) renderStudentDashboard();
      else renderStudentSetup();
    } else if (role === "faculty") {
      resp = await api("/api/auth/faculty-login", "POST", { teacher_id: $("teacherId").value, password });
      token = resp.token;
      if (resp.setup_complete) renderFacultyDashboard();
      else renderFacultySetup();
    } else {
      resp = await api("/api/auth/incharge-login", "POST", { incharge_id: $("inchargeId").value, password });
      token = resp.token;
      renderInchargeDashboard();
    }
  } catch (err) {
    toast(err.message === "Invalid USN" ? "Invalid USN" : err.message);
  }
});
async function loadSubjects(branch) {
  const data = await api(`/api/meta/subjects?branch=${branch}`);
  return data.subjects;
}

async function renderStudentSetup() {
  const box = $("studentSetup");
  box.innerHTML = `
    <h2>Student Profile Setup</h2>
    <label>Name</label><input id="sName" placeholder="Student Name" />
    <label>Photo URL</label><input id="sPhoto" placeholder="https://..." />
    <label>Branch</label><select id="sBranch"></select>
    <label>Select exactly 6 subjects</label>
    <div id="sSubjects" class="subject-grid"></div>
    <div class="actions"><button id="saveStudent">Create Account</button><button class="secondary" onclick="goLanding()">Logout</button></div>
  `;
  const select = $("sBranch");
  select.innerHTML = branches.map((b) => `<option value="${b}">${b}</option>`).join("");

  async function draw() {
    const subs = await loadSubjects(select.value);
    $("sSubjects").innerHTML = subs.map((s, i) => `<label><input type="checkbox" class="sSub" value="${s}" ${i < 6 ? "" : ""}/> ${s}</label>`).join("");
    document.querySelectorAll(".sSub").forEach((c) => c.addEventListener("change", () => {
      const checked = [...document.querySelectorAll(".sSub:checked")];
      if (checked.length > 6) {
        c.checked = false;
        toast("Select only 6 subjects");
      }
    }));
  }
  select.addEventListener("change", draw);
  await draw();

  $("saveStudent").onclick = async () => {
    try {
      const subjects = [...document.querySelectorAll(".sSub:checked")].map((x) => x.value);
      await api("/api/student/setup", "POST", { name: $("sName").value, photo_url: $("sPhoto").value, branch: $("sBranch").value, subjects });
      toast("Student account ready");
      renderStudentDashboard();
    } catch (err) { toast(err.message); }
  };
  show("studentSetup");
}

async function renderFacultySetup() {
  const box = $("facultySetup");
  box.innerHTML = `
    <h2>Faculty Profile Setup</h2>
    <label>Name</label><input id="fName" placeholder="Faculty Name" />
    <label>Branch</label><select id="fBranch"></select>
    <p id="fLimit" class="hint"></p>
    <div id="fSubjects" class="subject-grid"></div>
    <div class="actions"><button id="saveFaculty">Create Account</button><button class="secondary" onclick="goLanding()">Logout</button></div>
  `;
  const select = $("fBranch");
  select.innerHTML = facultyBranches.map((b) => `<option value="${b}">${b}</option>`).join("");

  function limitFor(branch) { return branch === "EC" ? 4 : 3; }

  async function draw() {
    const branch = select.value;
    const limit = limitFor(branch);
    $("fLimit").textContent = `Select 1 to ${limit} subjects`;
    const subs = await loadSubjects(branch);
    $("fSubjects").innerHTML = subs.map((s) => `<label><input type="checkbox" class="fSub" value="${s}"/> ${s}</label>`).join("");
    document.querySelectorAll(".fSub").forEach((c) => c.addEventListener("change", () => {
      const checked = [...document.querySelectorAll(".fSub:checked")];
      if (checked.length > limit) {
        c.checked = false;
        toast(`Only ${limit} subjects allowed for ${branch}`);
      }
    }));
  }
  select.addEventListener("change", draw);
  await draw();

  $("saveFaculty").onclick = async () => {
    try {
      const subjects = [...document.querySelectorAll(".fSub:checked")].map((x) => x.value);
      await api("/api/faculty/setup", "POST", { name: $("fName").value, branch: $("fBranch").value, subjects });
      toast("Faculty account ready");
      renderFacultyDashboard();
    } catch (err) { toast(err.message); }
  };
  show("facultySetup");
}
async function renderFacultyDashboard() {
  const profile = await api("/api/faculty/profile");
  const box = $("facultyDash");
  box.innerHTML = `
    <h2>Faculty Profile</h2>
    <p><b>Name:</b> ${profile.name || "-"} | <b>Teacher ID:</b> ${profile.teacher_id} | <b>Branch:</b> ${profile.branch || "-"}</p>
    <p><b>Handling subjects:</b> ${profile.subjects.map((s) => s.name).join(", ") || "-"}</p>
    <div class="actions">
      <button id="openMarks">Assignment and IA marks</button>
      <button id="openAtt">Attendance</button>
      <button class="secondary" onclick="goLanding()">Logout</button>
    </div>
    <div id="fWork"></div>
  `;

  const subOptions = profile.subjects.map((s) => `<option value="${s.id}">${s.name}</option>`).join("");

  $("openMarks").onclick = () => {
    $("fWork").innerHTML = `<label>Subject</label><select id="mSub">${subOptions}</select><button id="loadMarks">Load Sheet</button><div id="marksSheet"></div>`;
    $("loadMarks").onclick = loadMarksSheet;
  };

  $("openAtt").onclick = () => {
    $("fWork").innerHTML = `<label>Subject</label><select id="aSub">${subOptions}</select><button id="loadAtt">Load Sheet</button><div id="attSheet"></div>`;
    $("loadAtt").onclick = loadAttendanceSheet;
  };

  show("facultyDash");
}

async function loadMarksSheet() {
  const subject_id = $("mSub").value;
  const data = await api(`/api/faculty/marks?subject_id=${subject_id}`);
  $("marksSheet").innerHTML = `
    <div class="table-wrap"><table><thead><tr>
    <th>Sl</th><th>Name</th><th>USN</th><th>IA1/40</th><th>IA2/40</th><th>IA3/40</th><th>Avg IA/30</th><th>A1/30</th><th>A2/30</th><th>Avg Assign/20</th><th>CIE/50</th><th>Eligible</th><th>Save</th>
    </tr></thead><tbody>
    ${data.rows.map((r) => `<tr>
      <td>${r.serial}</td><td>${r.name}</td><td>${r.usn}</td>
      <td><input type="number" min="0" max="40" id="ia1_${r.student_id}" value="${r.ia1}"/></td>
      <td><input type="number" min="0" max="40" id="ia2_${r.student_id}" value="${r.ia2}"/></td>
      <td><input type="number" min="0" max="40" id="ia3_${r.student_id}" value="${r.ia3}"/></td>
      <td>${r.ia_avg_30}</td>
      <td><input type="number" min="0" max="30" id="a1_${r.student_id}" value="${r.assignment1}"/></td>
      <td><input type="number" min="0" max="30" id="a2_${r.student_id}" value="${r.assignment2}"/></td>
      <td>${r.assignment_avg_20}</td><td>${r.cie_50}</td><td>${r.eligible}</td>
      <td><button onclick="saveMarks(${subject_id},${r.student_id})">Save</button></td>
    </tr>`).join("")}
    </tbody></table></div>`;
}

async function saveMarks(subject_id, student_id) {
  try {
    await api("/api/faculty/marks/update", "POST", {
      subject_id,
      student_id,
      ia1: Number($(`ia1_${student_id}`).value),
      ia2: Number($(`ia2_${student_id}`).value),
      ia3: Number($(`ia3_${student_id}`).value),
      assignment1: Number($(`a1_${student_id}`).value),
      assignment2: Number($(`a2_${student_id}`).value),
    });
    await loadMarksSheet();
  } catch (err) { toast(err.message); }
}

async function loadAttendanceSheet() {
  const subject_id = $("aSub").value;
  const data = await api(`/api/faculty/attendance?subject_id=${subject_id}`);
  $("attSheet").innerHTML = `
    <div class="table-wrap"><table><thead><tr>
    <th>Sl</th><th>Name</th><th>USN</th><th>ASP %</th><th>Eligible</th><th>Save</th>
    </tr></thead><tbody>
    ${data.rows.map((r) => `<tr>
      <td>${r.serial}</td><td>${r.name}</td><td>${r.usn}</td>
      <td><input type="number" min="0" max="100" id="asp_${r.student_id}" value="${r.asp}"/></td>
      <td>${r.eligible}</td>
      <td><button onclick="saveAttendance(${subject_id},${r.student_id})">Save</button></td>
    </tr>`).join("")}
    </tbody></table></div>`;
}

async function saveAttendance(subject_id, student_id) {
  try {
    await api("/api/faculty/attendance/update", "POST", { subject_id, student_id, asp: Number($(`asp_${student_id}`).value) });
    await loadAttendanceSheet();
  } catch (err) { toast(err.message); }
}
async function renderStudentDashboard() {
  const profile = await api("/api/student/profile");
  const subjects = await api("/api/student/subjects");
  const box = $("studentDash");
  box.innerHTML = `
    <h2>Student Profile</h2>
    <p><img src="${profile.photo_url}" width="90" height="90" style="border-radius:50%;object-fit:cover;border:2px solid #0ea5e9" /></p>
    <p><b>Name:</b> ${profile.name || "-"} | <b>USN:</b> ${profile.usn} | <b>Branch:</b> ${profile.branch || "-"}</p>
    <div class="actions">
      <button id="statusCheck">Status Check</button>
      <button id="requestNoDue">Send No-due Request</button>
      <button id="hallTicket">Download Hall Ticket</button>
      <button class="secondary" onclick="goLanding()">Logout</button>
    </div>
    <div id="sWork"></div>
  `;

  $("statusCheck").onclick = () => {
    $("sWork").innerHTML = `
      <h3>Your Subjects</h3>
      <div class="grid-3">${subjects.subjects.map((s) => `<button onclick="showSubjectStatus(${s.id})">${s.name}</button>`).join("")}</div>
      <div id="subjectStatus"></div>
    `;
  };

  $("requestNoDue").onclick = async () => {
    try {
      const resp = await api("/api/student/clearance/request", "POST", {});
      toast(resp.message);
    } catch (err) { toast(err.message); }
  };

  $("hallTicket").onclick = async () => {
    try {
      const ticket = await api("/api/student/hall-ticket");
      $("sWork").innerHTML = `<h3>Exam Hall Ticket</h3><p><b>Name:</b> ${ticket.student_name}</p><p><b>USN:</b> ${ticket.usn}</p><p><b>Branch:</b> ${ticket.branch}</p><p><b>Signed by:</b> ${ticket.signed_by}</p><p class="pill">${ticket.status}</p>`;
    } catch (err) { toast(err.message); }
  };

  show("studentDash");
}

async function showSubjectStatus(subject_id) {
  try {
    const s = await api(`/api/student/status?subject_id=${subject_id}`);
    const badCie = !s.cie_eligible;
    const badAtt = !s.final_eligible && s.reasons.includes("Attendance criteria not satisfied");
    $("subjectStatus").innerHTML = `
      <h3>${s.subject}</h3>
      <p>IA1: ${s.ia1}, IA2: ${s.ia2}, IA3: ${s.ia3}, Avg IA/30: <b class="${badCie ? "bad" : ""}">${s.ia_avg_30}</b></p>
      <p>Assignment1: ${s.assignment1}, Assignment2: ${s.assignment2}, Avg Assignment/20: <b class="${badCie ? "bad" : ""}">${s.assignment_avg_20}</b></p>
      <p>CIE/50: <b class="${badCie ? "bad" : ""}">${s.cie_50}</b></p>
      <p>Attendance: <b class="${badAtt ? "bad" : ""}">${s.attendance}%</b></p>
      <p>Final Eligibility: <b class="${s.final_eligible ? "" : "bad"}">${s.final_eligible ? "YES" : "NO"}</b></p>
      ${s.reasons.length ? `<p class="bad">Reason: ${s.reasons.join(", ")}</p>` : ""}
      ${s.needs_payment ? `<p>Attendance is between 75% and 85%. Dummy fine payment required (Rs.200).</p><div class="qr"></div><button onclick="payFine(${subject_id})">Make Dummy Payment</button>` : ""}
    `;
  } catch (err) { toast(err.message); }
}

async function payFine(subject_id) {
  try {
    const resp = await api("/api/student/pay-fine", "POST", { subject_id });
    toast(resp.message);
    await showSubjectStatus(subject_id);
  } catch (err) { toast(err.message); }
}

async function renderInchargeDashboard() {
  const data = await api("/api/incharge/requests");
  const box = $("inchargeDash");
  box.innerHTML = `
    <h2>Department Incharge</h2>
    <div class="actions"><button onclick="renderInchargeDashboard()">Refresh</button><button class="secondary" onclick="goLanding()">Logout</button></div>
    <div class="table-wrap"><table><thead><tr><th>ID</th><th>Student</th><th>USN</th><th>Branch</th><th>Status</th><th>Created</th><th>Action</th></tr></thead><tbody>
    ${data.requests.map((r) => `<tr><td>${r.id}</td><td>${r.student_name}</td><td>${r.usn}</td><td>${r.branch}</td><td>${r.status}</td><td>${r.created_at}</td><td>${r.status === "approved" ? "Approved" : `<button onclick="approveReq(${r.id})">Approve</button>`}</td></tr>`).join("")}
    </tbody></table></div>
  `;
  show("inchargeDash");
}

async function approveReq(id) {
  try {
    await api(`/api/incharge/requests/${id}/approve`, "POST", {});
    await renderInchargeDashboard();
  } catch (err) { toast(err.message); }
}

initMeta().catch((e) => toast(e.message));
