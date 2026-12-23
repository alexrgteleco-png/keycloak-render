<#-- Campo de contraseña con botón de mostrar y aviso de mayúsculas -->
<#macro clave id etiqueta autocompletar error="" requerido=false foco=false>
<div class="g g-${id}">
  <label class="l" for="${id}">${etiqueta}<#if requerido> <span class="required" aria-hidden="true">*</span></#if></label>
  <div class="pw">
    <input class="i" type="password" id="${id}" name="${id}" autocomplete="${autocompletar}" <#if requerido>required</#if> <#if foco>autofocus</#if> <#if error?has_content>aria-invalid="true" aria-describedby="input-error-${id}"</#if>>
    <button class="eye" type="button" aria-label="${msg('showPassword')}" aria-controls="${id}" data-password-toggle data-icon-show="ic-eye" data-icon-hide="ic-eye off" data-label-show="${msg('showPassword')}" data-label-hide="${msg('hidePassword')}"><i class="ic-eye" aria-hidden="true"></i></button>
  </div>
  <p class="caps" hidden>${msg("iamCaps")}</p>
  <#if error?has_content><span class="err" id="input-error-${id}" role="alert">${kcSanitize(error)?no_esc}</span></#if>
</div>
</#macro>
