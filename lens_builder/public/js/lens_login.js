// Cohen Commercial sign-in page: wraps Frappe's own login form in a branded layout.
(function () {
	if (document.body.dataset.path !== "login" || document.body.classList.contains("lens-login")) return;
	const forms = document.querySelectorAll("section.for-login, section.for-email-login, section.for-signup, section.for-forgot, section.for-login-with-email-link");
	if (!forms.length) return;
	const parent = forms[0].parentElement;
	document.body.classList.add("lens-login");
	const year = new Date().getFullYear();
	const shell = document.createElement("div");
	shell.className = "lens-shell";
	shell.innerHTML = `
	<aside class="lens-brand" aria-hidden="false">
		<div class="lens-mark"><span class="mono"><img src="/assets/lens_builder/cc-logo-mark.png" alt=""></span><span class="name">Cohen Commercial<small>Commercial Real Estate</small></span></div>
		<div class="lens-pitch">
			<div class="eyebrow">Lens Builder</div>
			<h1>Monthly management reports, assembled for you.</h1>
			<p>Yardi reports arrive, get filed by property and month, and come together as one polished package for each owner.</p>
			<ul class="lens-points"><li>Reports load within minutes of arriving</li><li>Summaries written and approved in one place</li><li>One combined report for each landlord group</li></ul>
		</div>
		<div class="lens-foot"><span>&copy; ${year} Cohen Commercial</span><em>We Do It All For You</em></div>
		<svg class="lens-skyline" viewBox="0 0 800 300" preserveAspectRatio="none" aria-hidden="true"><path fill="#fff" d="M0 300V210h40v-40h30v60h25V140h50v90h20v-60h35v60h30V90h60v140h20v-80h40v80h25V160h30V60h55v170h20v-90h45v90h30v-50h40v50h25V120h50v110h30v-70h40v70h30v-40h40v110z"/></svg>
	</aside>
	<div class="lens-form"><div class="lens-form-inner"></div></div>`;
	parent.insertBefore(shell, forms[0]);
	const inner = shell.querySelector(".lens-form-inner");
	forms.forEach((f) => inner.appendChild(f));
	const help = document.createElement("p");
	help.className = "lens-help";
	help.textContent = "Trouble signing in? Contact your Cohen Commercial administrator.";
	inner.appendChild(help);
	// Their logo, with the CC monogram as a fallback if it cannot load.
	document.querySelectorAll(".page-card-head .app-logo").forEach((img) => {
		img.alt = "Cohen Commercial";
		img.onerror = () => img.remove();
		img.src = "/assets/lens_builder/cc-logo.png";
	});
	document.querySelectorAll("section.for-login .page-card-subtitle").forEach((p) => (p.textContent = "Sign in to Lens Builder to continue."));
	document.title = "Sign in · Cohen Commercial";
})();
