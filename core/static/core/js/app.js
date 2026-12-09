/* =========================================================================
   AGROKODIT — SCRIPTS GLOBALES (Tema Claro/Oscuro y Filtros Interactivos)
   ========================================================================= */

(function () {
    const THEME_KEY = 'agrokodit_theme_mode';

    function applyTheme(theme) {
        document.documentElement.setAttribute('data-theme', theme);
        try {
            localStorage.setItem(THEME_KEY, theme);
        } catch (e) {
            // Ignorar si storage no está disponible
        }
        const icon = document.getElementById('themeToggleIcon');
        if (icon) {
            icon.className = theme === 'dark' ? 'ti ti-sun' : 'ti ti-moon';
        }
    }

    window.toggleTheme = function () {
        const current = document.documentElement.getAttribute('data-theme') || 'light';
        applyTheme(current === 'light' ? 'dark' : 'light');
    };

    // Formateador automático de RUT chileno (XX.XXX.XXX-K)
    function formatRutChileno(raw) {
        const clean = (raw || '').replace(/[^0-9kK]/g, '').toUpperCase().slice(0, 9);
        if (clean.length <= 1) {
            return clean;
        }
        const cuerpo = clean.slice(0, -1);
        const dv = clean.slice(-1);
        const cuerpoConPuntos = cuerpo.replace(/\B(?=(\d{3})+(?!\d))/g, '.');
        return cuerpoConPuntos + '-' + dv;
    }

    // Formateador automático de teléfono chileno con prefijo base '+56 ' (+56 9 1234 5678)
    const TEL_PREFIX = '+56 ';
    function formatTelefonoChileno(raw) {
        let digits = (raw || '').replace(/\D/g, '');
        if (digits.startsWith('56')) {
            digits = digits.slice(2);
        }
        digits = digits.slice(0, 9);
        if (digits.length === 0) {
            return TEL_PREFIX;
        }
        if (digits.length <= 1) {
            return TEL_PREFIX + digits;
        }
        if (digits.length <= 5) {
            return TEL_PREFIX + digits.slice(0, 1) + ' ' + digits.slice(1);
        }
        return TEL_PREFIX + digits.slice(0, 1) + ' ' + digits.slice(1, 5) + ' ' + digits.slice(5);
    }

    // Aplicar tema guardado y comportamientos globales al cargar el DOM
    document.addEventListener('DOMContentLoaded', function () {
        let saved = 'light';
        try {
            saved = localStorage.getItem(THEME_KEY) || 'light';
        } catch (e) {
            saved = 'light';
        }
        applyTheme(saved);

        // Enganchar formateo automático de RUT en login, creación/edición de empleados y trabajadores
        const rutInputs = document.querySelectorAll('input[name="rut"], input[data-rut-format]');
        rutInputs.forEach(function (input) {
            input.setAttribute('maxlength', '12');
            if (input.value) {
                input.value = formatRutChileno(input.value);
            }
            input.addEventListener('input', function () {
                const formatted = formatRutChileno(input.value);
                if (input.value !== formatted) {
                    input.value = formatted;
                }
            });
            input.addEventListener('blur', function () {
                input.value = formatRutChileno(input.value);
            });
        });

        // Enganchar prefijo base '+56 ' y formateo chileno en todos los campos de teléfono
        const telInputs = document.querySelectorAll('input[name="telefono"], input[data-telefono-cl]');
        telInputs.forEach(function (input) {
            input.setAttribute('maxlength', '15');
            input.setAttribute('inputmode', 'tel');
            input.value = formatTelefonoChileno(input.value);

            function keepCursorAfterPrefix() {
                if (typeof input.selectionStart === 'number' && input.selectionStart < TEL_PREFIX.length) {
                    const pos = Math.max(TEL_PREFIX.length, input.value.length);
                    input.setSelectionRange(pos, pos);
                }
            }

            input.addEventListener('focus', function () {
                if (!input.value.startsWith(TEL_PREFIX)) {
                    input.value = formatTelefonoChileno(input.value);
                }
                setTimeout(keepCursorAfterPrefix, 0);
            });

            input.addEventListener('click', keepCursorAfterPrefix);

            input.addEventListener('keydown', function (e) {
                const start = input.selectionStart;
                const end = input.selectionEnd;
                if (e.key === 'Backspace' && start <= TEL_PREFIX.length && end <= TEL_PREFIX.length) {
                    e.preventDefault();
                } else if (e.key === 'Delete' && start < TEL_PREFIX.length) {
                    e.preventDefault();
                }
            });

            input.addEventListener('input', function () {
                const formatted = formatTelefonoChileno(input.value);
                if (input.value !== formatted) {
                    input.value = formatted;
                }
            });

            input.addEventListener('blur', function () {
                input.value = formatTelefonoChileno(input.value);
            });
        });

        // Filtro de secciones en la página unificada de Campo (Todo / Predios / Huertos / Cuarteles)
        const filterButtons = document.querySelectorAll('[data-campo-filter]');
        const sections = document.querySelectorAll('[data-campo-section]');

        if (filterButtons.length && sections.length) {
            filterButtons.forEach(function (btn) {
                btn.addEventListener('click', function () {
                    const target = btn.getAttribute('data-campo-filter');

                    filterButtons.forEach(function (b) {
                        b.classList.remove('active');
                    });
                    btn.classList.add('active');

                    sections.forEach(function (sec) {
                        const secName = sec.getAttribute('data-campo-section');
                        if (target === 'todos' || secName === target) {
                            sec.style.display = '';
                        } else {
                            sec.style.display = 'none';
                        }
                    });
                });
            });
        }

        // Búsqueda instantánea en la página de Campo
        const searchInput = document.getElementById('campoSearchInput');
        if (searchInput) {
            searchInput.addEventListener('input', function () {
                const term = searchInput.value.trim().toLowerCase();
                document.querySelectorAll('[data-campo-row]').forEach(function (row) {
                    const text = row.textContent.toLowerCase();
                    row.style.display = text.includes(term) ? '' : 'none';
                });
            });
        }

        // Búsqueda y filtro rápido en la página de Labores
        const laborFilterBtns = document.querySelectorAll('[data-labor-filter]');
        const laborCards = document.querySelectorAll('[data-labor-card]');
        const laborSearch = document.getElementById('laborSearchInput');
        let activeLaborFilter = 'todas';

        function applyLaborFilters() {
            const term = laborSearch ? normalizeText(laborSearch.value.trim()) : '';
            laborCards.forEach(function (card) {
                const kind = card.getAttribute('data-labor-kind');
                const matchesKind = activeLaborFilter === 'todas' || kind === activeLaborFilter;
                const matchesSearch = !term || normalizeText(card.textContent).includes(term);
                card.style.display = (matchesKind && matchesSearch) ? '' : 'none';
            });
        }

        if (laborFilterBtns.length) {
            laborFilterBtns.forEach(function (btn) {
                btn.addEventListener('click', function () {
                    activeLaborFilter = btn.getAttribute('data-labor-filter');
                    laborFilterBtns.forEach(function (b) { b.classList.remove('active'); });
                    btn.classList.add('active');
                    applyLaborFilters();
                });
            });
        }
        if (laborSearch) {
            laborSearch.addEventListener('input', applyLaborFilters);
        }

        // Combobox buscable de Empleados dentro de cada card de Labor
        function normalizeText(str) {
            return (str || '')
                .toLowerCase()
                .normalize('NFD')
                .replace(/[\u0300-\u036f]/g, '');
        }

        const comboboxes = document.querySelectorAll('[data-empleado-combobox]');
        if (comboboxes.length) {
            comboboxes.forEach(function (box) {
                const textInput = box.querySelector('[data-combobox-input]');
                const hiddenInput = box.querySelector('[data-combobox-value]');
                const toggleBtn = box.querySelector('[data-combobox-toggle]');
                const options = box.querySelectorAll('[data-combobox-option]');
                const emptyMsg = box.querySelector('[data-combobox-empty]');

                function openMenu() {
                    comboboxes.forEach(function (other) {
                        if (other !== box) other.classList.remove('open');
                    });
                    box.classList.add('open');
                    filterOptions();
                }

                function closeMenu() {
                    box.classList.remove('open');
                }

                function filterOptions() {
                    const query = normalizeText(textInput.value.trim());
                    let visibleCount = 0;
                    options.forEach(function (opt) {
                        const haystack = normalizeText(opt.getAttribute('data-search') || opt.textContent);
                        const show = !query || haystack.includes(query);
                        opt.style.display = show ? '' : 'none';
                        if (show) visibleCount += 1;
                    });
                    if (emptyMsg) {
                        emptyMsg.style.display = visibleCount === 0 ? 'block' : 'none';
                    }
                }

                textInput.addEventListener('focus', openMenu);
                textInput.addEventListener('input', function () {
                    hiddenInput.value = '';
                    openMenu();
                });

                if (toggleBtn) {
                    toggleBtn.addEventListener('click', function (e) {
                        e.preventDefault();
                        e.stopPropagation();
                        if (box.classList.contains('open')) {
                            closeMenu();
                        } else {
                            textInput.focus();
                            openMenu();
                        }
                    });
                }

                options.forEach(function (opt) {
                    opt.addEventListener('click', function () {
                        const empId = opt.getAttribute('data-id');
                        const empLabel = opt.getAttribute('data-label');
                        hiddenInput.value = empId;
                        textInput.value = empLabel;
                        options.forEach(function (o) { o.classList.remove('selected'); });
                        opt.classList.add('selected');
                        closeMenu();
                    });
                });
            });

            document.addEventListener('click', function (e) {
                comboboxes.forEach(function (box) {
                    if (!box.contains(e.target)) {
                        box.classList.remove('open');
                    }
                });
            });
        }
    });
})();
