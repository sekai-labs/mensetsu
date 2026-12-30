export const GREENHOUSE_SOURCE_URL = 'https://job-boards.greenhouse.io/gitlab/jobs/8629019002';

export const GREENHOUSE_FORM_HTML = `
  <header class="job__title"><h1>Director, Support</h1></header>
  <div class="job__location">Remote</div>
  <div class="job__description"><p>Synthetic job description used only by the adapter tests.</p></div>
  <form id="application-form" action="/gitlab/jobs/8629019002" method="get">
    <div class="field">
      <label for="first_name">First name</label>
      <input type="text" id="first_name" name="first_name" autocomplete="given-name" />
    </div>
    <div class="field">
      <label for="last_name">Last name</label>
      <input type="text" id="last_name" name="last_name" autocomplete="family-name" />
    </div>
    <div class="field">
      <label for="email">Email</label>
      <input type="email" id="email" name="email" autocomplete="email" />
    </div>
    <div class="field">
      <label for="phone">Phone</label>
      <input type="tel" id="phone" name="phone" autocomplete="tel" />
    </div>
    <div class="field">
      <label for="location">Location</label>
      <input type="text" id="location" name="location" autocomplete="address-level2" />
    </div>
    <div class="field">
      <label for="cover_letter">Cover letter</label>
      <input type="file" id="cover_letter" name="cover_letter" />
    </div>
    <div class="field">
      <label for="resume">Resume/CV</label>
      <input type="file" id="resume" name="resume" required />
    </div>
    <button type="submit">Submit application</button>
  </form>
`;

export const GREENHOUSE_CONFIRMATION_HTML = `
  <main class="confirmation__content">
    <h1>Thank you for applying to GitLab!</h1>
  </main>
`;

export const TOPCV_SOURCE_URL = 'https://www.topcv.vn/viec-lam/backend-developer-123.html';

export const TOPCV_JOB_DETAIL_HTML = `
  <main class="job-detail">
    <h1 class="box-header-job__title">Backend Developer</h1>
    <div class="box-company-info__detail">
      <a class="name" href="/cong-ty/digilife">CÔNG TY TNHH DỊCH VỤ SỐ DIGILIFE VIỆT NAM</a>
    </div>
  </main>
`;
