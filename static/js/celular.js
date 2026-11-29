/* Mascara de celular (305)-555-0123 para input[data-mascara="celular"]. Sin dependencias. */
(function () {
    var MSG = 'El celular debe tener 10 dígitos y no puede empezar con 1.';

    function soloDigitos(valor) {
        var d = String(valor || '').replace(/\D/g, '');
        while (d.charAt(0) === '1') d = d.slice(1);   // codigo de pais o primer digito invalido
        return d.slice(0, 10);
    }

    function formatear(d) {
        if (!d.length) return '';
        if (d.length <= 3) return '(' + d;
        if (d.length <= 6) return '(' + d.slice(0, 3) + ')-' + d.slice(3);
        return '(' + d.slice(0, 3) + ')-' + d.slice(3, 6) + '-' + d.slice(6);
    }

    function aplicar(input) {
        var d = soloDigitos(input.value);
        var f = formatear(d);
        if (input.value !== f) input.value = f;
        input.setCustomValidity(d.length === 10 ? '' : MSG);
    }

    function iniciar(input) {
        aplicar(input);
        input.addEventListener('input', function () { aplicar(input); });
        input.addEventListener('blur', function () { aplicar(input); });
        if (input.form) {
            input.form.addEventListener('submit', function (ev) {
                aplicar(input);
                if (!input.checkValidity()) { ev.preventDefault(); input.reportValidity(); }
            });
        }
    }

    function arrancar() {
        var campos = document.querySelectorAll('input[data-mascara="celular"]');
        for (var i = 0; i < campos.length; i++) iniciar(campos[i]);
    }

    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', arrancar);
    else arrancar();
})();
