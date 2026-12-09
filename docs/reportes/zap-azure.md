# ZAP Scanning Report

ZAP by [Checkmarx](https://checkmarx.com/).


## Summary of Alerts

| Risk Level | Number of Alerts |
| --- | --- |
| High | 0 |
| Medium | 1 |
| Low | 2 |
| Informational | 5 |




## Insights

| Level | Reason | Site | Description | Statistic |
| --- | --- | --- | --- | --- |
| Info | Informational | https://app-notia-515e00.azurewebsites.net | Percentage of responses with status code 2xx | 26 % |
| Info | Informational | https://app-notia-515e00.azurewebsites.net | Percentage of responses with status code 3xx | 9 % |
| Info | Informational | https://app-notia-515e00.azurewebsites.net | Percentage of responses with status code 4xx | 63 % |
| Info | Informational | https://app-notia-515e00.azurewebsites.net | Percentage of endpoints with content type application/json | 62 % |
| Info | Informational | https://app-notia-515e00.azurewebsites.net | Percentage of endpoints with content type text/css | 1 % |
| Info | Informational | https://app-notia-515e00.azurewebsites.net | Percentage of endpoints with content type text/html | 17 % |
| Info | Informational | https://app-notia-515e00.azurewebsites.net | Percentage of endpoints with method GET | 98 % |
| Info | Informational | https://app-notia-515e00.azurewebsites.net | Percentage of endpoints with method POST | 1 % |
| Info | Informational | https://app-notia-515e00.azurewebsites.net | Count of total endpoints | 58    |
| Info | Informational | https://app-notia-515e00.azurewebsites.net | Percentage of slow responses | 65 % |







## Alerts

| Name | Risk Level | Number of Instances |
| --- | --- | --- |
| Absence of Anti-CSRF Tokens | Medium | 1 |
| Cookie No HttpOnly Flag | Low | 1 |
| Cross-Origin-Embedder-Policy Header Missing or Invalid | Low | Systemic |
| Modern Web Application | Informational | 5 |
| Non-Storable Content | Informational | Systemic |
| Re-examine Cache-control Directives | Informational | Systemic |
| Session Management Response Identified | Informational | 1 |
| Storable and Cacheable Content | Informational | Systemic |




## Alert Detail



### [ Absence of Anti-CSRF Tokens ](https://www.zaproxy.org/docs/alerts/10202/)



##### Medium (Low)

### Description

No Anti-CSRF tokens were found in a HTML submission form.
A cross-site request forgery is an attack that involves forcing a victim to send an HTTP request to a target destination without their knowledge or intent in order to perform an action as the victim. The underlying cause is application functionality using predictable URL/form actions in a repeatable way. The nature of the attack is that CSRF exploits the trust that a web site has for a user. By contrast, cross-site scripting (XSS) exploits the trust that a user has for a web site. Like XSS, CSRF attacks are not necessarily cross-site, but they can be. Cross-site request forgery is also known as CSRF, XSRF, one-click attack, session riding, confused deputy, and sea surf.

CSRF attacks are effective in a number of situations, including:
    * The victim has an active session on the target site.
    * The victim is authenticated via HTTP auth on the target site.
    * The victim is on the same local network as the target site.

CSRF has primarily been used to perform an action against a target site using the victim's privileges, but recent techniques have been discovered to disclose information by gaining access to the response. The risk of information disclosure is dramatically increased when the target site is vulnerable to XSS, because XSS can be used as a platform for CSRF, allowing the attack to operate within the bounds of the same-origin policy.

* URL: https://app-notia-515e00.azurewebsites.net/ingresar/
  * Node Name: `https://app-notia-515e00.azurewebsites.net/ingresar/`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `<form class="formulario svelte-18qwuxi" method="post" novalidate="">`
  * Other Info: `No known Anti-CSRF token [anticsrf, CSRFToken, __RequestVerificationToken, csrfmiddlewaretoken, authenticity_token, OWASP_CSRFTOKEN, anoncsrf, csrf_token, _csrf, _csrfSecret, __csrf_magic, CSRF, _token, _csrf_token, _csrfToken] was found in the following HTML form: [Form 1: "clave" "correo" ].`


Instances: 1

### Solution

Phase: Architecture and Design
Use a vetted library or framework that does not allow this weakness to occur or provides constructs that make this weakness easier to avoid.
For example, use anti-CSRF packages such as the OWASP CSRFGuard.

Phase: Implementation
Ensure that your application is free of cross-site scripting issues, because most CSRF defenses can be bypassed using attacker-controlled script.

Phase: Architecture and Design
Generate a unique nonce for each form, place the nonce into the form, and verify the nonce upon receipt of the form. Be sure that the nonce is not predictable (CWE-330).
Note that this can be bypassed using XSS.

Identify especially dangerous operations. When the user performs a dangerous operation, send a separate confirmation request to ensure that the user intended to perform that operation.
Note that this can be bypassed using XSS.

Use the ESAPI Session Management control.
This control includes a component for CSRF.

Do not use the GET method for any request that triggers a state change.

Phase: Implementation
Check the HTTP Referer header to see if the request originated from an expected page. This could break legitimate functionality, because users or proxies may have disabled sending the Referer for privacy reasons.

### Reference


* [ https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html ](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html)
* [ https://cwe.mitre.org/data/definitions/352.html ](https://cwe.mitre.org/data/definitions/352.html)


#### CWE Id: [ 352 ](https://cwe.mitre.org/data/definitions/352.html)


#### WASC Id: 9

#### Source ID: 3

### [ Cookie No HttpOnly Flag ](https://www.zaproxy.org/docs/alerts/10010/)



##### Low (Medium)

### Description

A cookie has been set without the HttpOnly flag, which means that the cookie can be accessed by JavaScript. If a malicious script can be run on this page then the cookie will be accessible and can be transmitted to another site. If this is a session cookie then session hijacking may be possible.

* URL: https://app-notia-515e00.azurewebsites.net/api/auth/csrf
  * Node Name: `https://app-notia-515e00.azurewebsites.net/api/auth/csrf`
  * Method: `GET`
  * Parameter: `csrftoken`
  * Attack: ``
  * Evidence: `Set-Cookie: csrftoken`
  * Other Info: ``


Instances: 1

### Solution

Ensure that the HttpOnly flag is set for all cookies.

### Reference


* [ https://community.owasp.org/HttpOnly ](https://community.owasp.org/HttpOnly)


#### CWE Id: [ 1004 ](https://cwe.mitre.org/data/definitions/1004.html)


#### WASC Id: 13

#### Source ID: 3

### [ Cross-Origin-Embedder-Policy Header Missing or Invalid ](https://www.zaproxy.org/docs/alerts/90004/)



##### Low (Medium)

### Description

Cross-Origin-Embedder-Policy header is a response header that prevents a document from loading any cross-origin resources that don't explicitly grant the document permission (using CORP or CORS).

* URL: https://app-notia-515e00.azurewebsites.net/
  * Node Name: `https://app-notia-515e00.azurewebsites.net/`
  * Method: `GET`
  * Parameter: `Cross-Origin-Embedder-Policy`
  * Attack: ``
  * Evidence: ``
  * Other Info: ``
* URL: https://app-notia-515e00.azurewebsites.net/alumno/
  * Node Name: `https://app-notia-515e00.azurewebsites.net/alumno/`
  * Method: `GET`
  * Parameter: `Cross-Origin-Embedder-Policy`
  * Attack: ``
  * Evidence: ``
  * Other Info: ``
* URL: https://app-notia-515e00.azurewebsites.net/alumno/fin/
  * Node Name: `https://app-notia-515e00.azurewebsites.net/alumno/fin/`
  * Method: `GET`
  * Parameter: `Cross-Origin-Embedder-Policy`
  * Attack: ``
  * Evidence: ``
  * Other Info: ``
* URL: https://app-notia-515e00.azurewebsites.net/alumno/prueba/
  * Node Name: `https://app-notia-515e00.azurewebsites.net/alumno/prueba/`
  * Method: `GET`
  * Parameter: `Cross-Origin-Embedder-Policy`
  * Attack: ``
  * Evidence: ``
  * Other Info: ``
* URL: https://app-notia-515e00.azurewebsites.net/privacidad/
  * Node Name: `https://app-notia-515e00.azurewebsites.net/privacidad/`
  * Method: `GET`
  * Parameter: `Cross-Origin-Embedder-Policy`
  * Attack: ``
  * Evidence: ``
  * Other Info: ``

Instances: Systemic


### Solution

Ensure that the application/web server sets the Cross-Origin-Embedder-Policy header appropriately, and that it sets the Cross-Origin-Embedder-Policy header to 'require-corp' for documents.
If possible, ensure that the end user uses a standards-compliant and modern web browser that supports the Cross-Origin-Embedder-Policy header (https://caniuse.com/mdn-http_headers_cross-origin-embedder-policy).

### Reference


* [ https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Cross-Origin-Embedder-Policy ](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Cross-Origin-Embedder-Policy)


#### CWE Id: [ 693 ](https://cwe.mitre.org/data/definitions/693.html)


#### WASC Id: 14

#### Source ID: 3

### [ Modern Web Application ](https://www.zaproxy.org/docs/alerts/10109/)



##### Informational (Medium)

### Description

The application appears to be a modern web application. If you need to explore it automatically then the Client Spider may well be more effective than the standard one.

* URL: https://app-notia-515e00.azurewebsites.net/alumno/
  * Node Name: `https://app-notia-515e00.azurewebsites.net/alumno/`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `<script>(function(){let e=async e=>{await(await e())()};(self.Astro||(self.Astro={})).load=e,window.dispatchEvent(new Event(`astro:load`))})();</script>`
  * Other Info: `No links have been found while there are scripts, which is an indication that this is a modern web application.`
* URL: https://app-notia-515e00.azurewebsites.net/alumno/fin/
  * Node Name: `https://app-notia-515e00.azurewebsites.net/alumno/fin/`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `<script>(function(){let e=async e=>{await(await e())()};(self.Astro||(self.Astro={})).load=e,window.dispatchEvent(new Event(`astro:load`))})();</script>`
  * Other Info: `No links have been found while there are scripts, which is an indication that this is a modern web application.`
* URL: https://app-notia-515e00.azurewebsites.net/alumno/preparar/
  * Node Name: `https://app-notia-515e00.azurewebsites.net/alumno/preparar/`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `<script>(function(){let e=async e=>{await(await e())()};(self.Astro||(self.Astro={})).load=e,window.dispatchEvent(new Event(`astro:load`))})();</script>`
  * Other Info: `No links have been found while there are scripts, which is an indication that this is a modern web application.`
* URL: https://app-notia-515e00.azurewebsites.net/alumno/prueba/
  * Node Name: `https://app-notia-515e00.azurewebsites.net/alumno/prueba/`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `<script>(function(){let e=async e=>{await(await e())()};(self.Astro||(self.Astro={})).load=e,window.dispatchEvent(new Event(`astro:load`))})();</script>`
  * Other Info: `No links have been found while there are scripts, which is an indication that this is a modern web application.`
* URL: https://app-notia-515e00.azurewebsites.net/alumno/resultados/
  * Node Name: `https://app-notia-515e00.azurewebsites.net/alumno/resultados/`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `<script>(function(){let e=async e=>{await(await e())()};(self.Astro||(self.Astro={})).load=e,window.dispatchEvent(new Event(`astro:load`))})();</script>`
  * Other Info: `No links have been found while there are scripts, which is an indication that this is a modern web application.`


Instances: 5

### Solution

This is an informational alert and so no changes are required.

### Reference




#### Source ID: 3

### [ Non-Storable Content ](https://www.zaproxy.org/docs/alerts/10049/)



##### Informational (Medium)

### Description

The response contents are not storable by caching components such as proxy servers. If the response does not contain sensitive, personal or user-specific information, it may benefit from being stored and cached, to improve performance.

* URL: https://app-notia-515e00.azurewebsites.net/api/auth/cambiar-password
  * Node Name: `https://app-notia-515e00.azurewebsites.net/api/auth/cambiar-password`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `no-store`
  * Other Info: ``
* URL: https://app-notia-515e00.azurewebsites.net/api/auth/csrf
  * Node Name: `https://app-notia-515e00.azurewebsites.net/api/auth/csrf`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `no-store`
  * Other Info: ``
* URL: https://app-notia-515e00.azurewebsites.net/api/auth/login
  * Node Name: `https://app-notia-515e00.azurewebsites.net/api/auth/login`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `no-store`
  * Other Info: ``
* URL: https://app-notia-515e00.azurewebsites.net/api/auth/logout
  * Node Name: `https://app-notia-515e00.azurewebsites.net/api/auth/logout`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `no-store`
  * Other Info: ``
* URL: https://app-notia-515e00.azurewebsites.net/api/auth/mfa/enrolar
  * Node Name: `https://app-notia-515e00.azurewebsites.net/api/auth/mfa/enrolar`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `no-store`
  * Other Info: ``

Instances: Systemic


### Solution

The content may be marked as storable by ensuring that the following conditions are satisfied:
The request method must be understood by the cache and defined as being cacheable ("GET", "HEAD", and "POST" are currently defined as cacheable)
The response status code must be understood by the cache (one of the 1XX, 2XX, 3XX, 4XX, or 5XX response classes are generally understood)
The "no-store" cache directive must not appear in the request or response header fields
For caching by "shared" caches such as "proxy" caches, the "private" response directive must not appear in the response
For caching by "shared" caches such as "proxy" caches, the "Authorization" header field must not appear in the request, unless the response explicitly allows it (using one of the "must-revalidate", "public", or "s-maxage" Cache-Control response directives)
In addition to the conditions above, at least one of the following conditions must also be satisfied by the response:
It must contain an "Expires" header field
It must contain a "max-age" response directive
For "shared" caches such as "proxy" caches, it must contain a "s-maxage" response directive
It must contain a "Cache Control Extension" that allows it to be cached
It must have a status code that is defined as cacheable by default (200, 203, 204, 206, 300, 301, 404, 405, 410, 414, 501).

### Reference


* [ https://datatracker.ietf.org/doc/html/rfc7234 ](https://datatracker.ietf.org/doc/html/rfc7234)
* [ https://datatracker.ietf.org/doc/html/rfc7231 ](https://datatracker.ietf.org/doc/html/rfc7231)
* [ https://www.w3.org/Protocols/rfc2616/rfc2616-sec13.html ](https://www.w3.org/Protocols/rfc2616/rfc2616-sec13.html)


#### CWE Id: [ 524 ](https://cwe.mitre.org/data/definitions/524.html)


#### WASC Id: 13

#### Source ID: 3

### [ Re-examine Cache-control Directives ](https://www.zaproxy.org/docs/alerts/10015/)



##### Informational (Low)

### Description

The cache-control header has not been set properly or is missing, allowing the browser and proxies to cache content. For static assets like css, js, or image files this might be intended, however, the resources should be reviewed to ensure that no sensitive content will be cached.

* URL: https://app-notia-515e00.azurewebsites.net/
  * Node Name: `https://app-notia-515e00.azurewebsites.net/`
  * Method: `GET`
  * Parameter: `cache-control`
  * Attack: ``
  * Evidence: `max-age=60, public`
  * Other Info: ``
* URL: https://app-notia-515e00.azurewebsites.net/alumno/
  * Node Name: `https://app-notia-515e00.azurewebsites.net/alumno/`
  * Method: `GET`
  * Parameter: `cache-control`
  * Attack: ``
  * Evidence: `max-age=60, public`
  * Other Info: ``
* URL: https://app-notia-515e00.azurewebsites.net/alumno/fin/
  * Node Name: `https://app-notia-515e00.azurewebsites.net/alumno/fin/`
  * Method: `GET`
  * Parameter: `cache-control`
  * Attack: ``
  * Evidence: `max-age=60, public`
  * Other Info: ``
* URL: https://app-notia-515e00.azurewebsites.net/alumno/resultados/
  * Node Name: `https://app-notia-515e00.azurewebsites.net/alumno/resultados/`
  * Method: `GET`
  * Parameter: `cache-control`
  * Attack: ``
  * Evidence: `max-age=60, public`
  * Other Info: ``
* URL: https://app-notia-515e00.azurewebsites.net/cambiar-clave/
  * Node Name: `https://app-notia-515e00.azurewebsites.net/cambiar-clave/`
  * Method: `GET`
  * Parameter: `cache-control`
  * Attack: ``
  * Evidence: `max-age=60, public`
  * Other Info: ``

Instances: Systemic


### Solution

For secure content, ensure the cache-control HTTP header is set with "no-cache, no-store, must-revalidate". If an asset should be cached consider setting the directives "public, max-age, immutable".

### Reference


* [ https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html#web-content-caching ](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html#web-content-caching)
* [ https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Cache-Control ](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Cache-Control)
* [ https://grayduck.mn/2021/09/13/cache-control-recommendations/ ](https://grayduck.mn/2021/09/13/cache-control-recommendations/)


#### CWE Id: [ 525 ](https://cwe.mitre.org/data/definitions/525.html)


#### WASC Id: 13

#### Source ID: 3

### [ Session Management Response Identified ](https://www.zaproxy.org/docs/alerts/10112/)



##### Informational (Medium)

### Description

The given response has been identified as containing a session management token. The 'Other Info' field contains a set of header tokens that can be used in the Header Based Session Management Method. If the request is in a context which has a Session Management Method set to "Auto-Detect" then this rule will change the session management to use the tokens identified.

* URL: https://app-notia-515e00.azurewebsites.net/api/auth/csrf
  * Node Name: `https://app-notia-515e00.azurewebsites.net/api/auth/csrf`
  * Method: `GET`
  * Parameter: `csrftoken`
  * Attack: ``
  * Evidence: `csrftoken`
  * Other Info: `cookie:csrftoken`


Instances: 1

### Solution

This is an informational alert rather than a vulnerability and so there is nothing to fix.

### Reference


* [ https://www.zaproxy.org/docs/desktop/addons/authentication-helper/session-mgmt-id/ ](https://www.zaproxy.org/docs/desktop/addons/authentication-helper/session-mgmt-id/)



#### Source ID: 3

### [ Storable and Cacheable Content ](https://www.zaproxy.org/docs/alerts/10049/)



##### Informational (Medium)

### Description

The response contents are storable by caching components such as proxy servers, and may be retrieved directly from the cache, rather than from the origin server by the caching servers, in response to similar requests from other users. If the response data is sensitive, personal or user-specific, this may result in sensitive information being leaked. In some cases, this may even result in a user gaining complete control of the session of another user, depending on the configuration of the caching components in use in their environment. This is primarily an issue where "shared" caching servers such as "proxy" caches are configured on the local network. This configuration is typically found in corporate or educational environments, for instance.

* URL: https://app-notia-515e00.azurewebsites.net/
  * Node Name: `https://app-notia-515e00.azurewebsites.net/`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `max-age=60`
  * Other Info: ``
* URL: https://app-notia-515e00.azurewebsites.net/alumno/
  * Node Name: `https://app-notia-515e00.azurewebsites.net/alumno/`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `max-age=60`
  * Other Info: ``
* URL: https://app-notia-515e00.azurewebsites.net/alumno/fin/
  * Node Name: `https://app-notia-515e00.azurewebsites.net/alumno/fin/`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `max-age=60`
  * Other Info: ``
* URL: https://app-notia-515e00.azurewebsites.net/alumno/prueba/
  * Node Name: `https://app-notia-515e00.azurewebsites.net/alumno/prueba/`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `max-age=60`
  * Other Info: ``
* URL: https://app-notia-515e00.azurewebsites.net/privacidad/
  * Node Name: `https://app-notia-515e00.azurewebsites.net/privacidad/`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `max-age=60`
  * Other Info: ``

Instances: Systemic


### Solution

Validate that the response does not contain sensitive, personal or user-specific information. If it does, consider the use of the following HTTP response headers, to limit, or prevent the content being stored and retrieved from the cache by another user:
Cache-Control: no-cache, no-store, must-revalidate, private
Pragma: no-cache
Expires: 0
This configuration directs both HTTP 1.0 and HTTP 1.1 compliant caching servers to not store the response, and to not retrieve the response (without validation) from the cache, in response to a similar request.

### Reference


* [ https://datatracker.ietf.org/doc/html/rfc7234 ](https://datatracker.ietf.org/doc/html/rfc7234)
* [ https://datatracker.ietf.org/doc/html/rfc7231 ](https://datatracker.ietf.org/doc/html/rfc7231)
* [ https://www.w3.org/Protocols/rfc2616/rfc2616-sec13.html ](https://www.w3.org/Protocols/rfc2616/rfc2616-sec13.html)


#### CWE Id: [ 524 ](https://cwe.mitre.org/data/definitions/524.html)


#### WASC Id: 13

#### Source ID: 3


