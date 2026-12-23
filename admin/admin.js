// === ФУНКЦИЯ ДЛЯ ЗАЩИТЫ ОТ XSS В АДМИНКЕ ===
window.escapeHTML = function(str) {
    if (str === null || str === undefined) return '';
    return str.toString()
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#039;");
};

const Admin = {
    lang: 'ru',

    // Храним текущие фильтры
    searchQuery: '',
    filterStatus: '',
    filterDateFrom: '',
    filterDateTo: '',
    sortField: 'date',
    sortDir: 'desc',

    init: function() {
        this.lang = document.documentElement.lang === 'uk' ? 'ua' : 'ru';
        if(window.location.pathname.includes('products')) {
            this.load();
        }
    },

    // --- ФИЛЬТРЫ И СОРТИРОВКА ---
    onSearchInput: function(val) {
        this.searchQuery = val.trim();
        this.loadOrders();
    },

    applyFilter: function() {
        this.filterStatus = document.getElementById('f_status').value;
        this.filterDateFrom = document.getElementById('f_date_from').value;
        this.filterDateTo = document.getElementById('f_date_to').value;
        this.loadOrders();
    },

    resetFilters: function() {
        document.getElementById('f_search').value = '';
        document.getElementById('f_status').value = '';
        document.getElementById('f_date_from').value = '';
        document.getElementById('f_date_to').value = '';

        this.searchQuery = '';
        this.filterStatus = '';
        this.filterDateFrom = '';
        this.filterDateTo = '';
        this.loadOrders();
    },

    sortBy: function(field) {
        if (this.sortField === field) {
            this.sortDir = (this.sortDir === 'asc') ? 'desc' : 'asc';
        } else {
            this.sortField = field;
            this.sortDir = 'desc'; // Для заказов лучше по умолчанию DESC (новые сверху)
        }
        this.updateSortIcons();
        this.loadOrders();
    },

    updateSortIcons: function() {
        document.querySelectorAll('.data-table th').forEach(th => {
            th.classList.remove('sort-asc', 'sort-desc');
            if (th.dataset.sort === this.sortField) {
                th.classList.add(this.sortDir === 'asc' ? 'sort-asc' : 'sort-desc');
            }
        });
    },
    // ----------------------------

    loadOrders: async function() {
        const tbody = document.getElementById('ordersTableBody');
        const loadingText = this.lang === 'ua' ? 'Завантаження...' : 'Загрузка...';

        if (tbody) {
            tbody.innerHTML = `<tr><td colspan="8" style="text-align:center; padding:20px;">${loadingText}</td></tr>`;
        }

        // Собираем параметры для URL
        const params = new URLSearchParams({
            search: this.searchQuery,
            status: this.filterStatus,
            date_from: this.filterDateFrom,
            date_to: this.filterDateTo,
            sort_by: this.sortField,
            sort_dir: (this.sortField === 'def') ? 'asc' : this.sortDir
        });

        try {
            const res = await fetch(`/api/admin/orders?${params.toString()}`);
            const data = await res.json();

            if (data.success) {
                this.renderTable(data.orders);
                this.updateSortIcons(); // Обновляем стрелочки
            } else {
                if(tbody) tbody.innerHTML = `<tr><td colspan="8" style="color:red; text-align:center;">Error: ${data.error}</td></tr>`;
                if(data.error === 'Auth required') location.href = `/admin/${this.lang}/login`;
            }
        } catch (e) {
            console.error(e);
            if(tbody) tbody.innerHTML = '<tr><td colspan="8" style="color:red; text-align:center;">Server Error</td></tr>';
        }
    },

    // Добавьте это внутрь объекта Admin в admin.js
    updateItemQty: async function(orderId, productId, newQty) {
        if (newQty < 1) return;
        try {
            const res = await fetch('/api/admin/order/update_item', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({
                    order_id: orderId,
                    product_id: productId,
                    qty: parseInt(newQty)
                })
            });
            const data = await res.json();
            if (data.success) {
                // Перезагружаем таблицу, чтобы обновилась итоговая сумма заказа
                this.loadOrders();
            } else {
                alert("Ошибка: " + data.error);
            }
        } catch(e) {
            console.error(e);
            alert("Ошибка сети");
        }
    },

    renderTable: function(orders) {
        const tbody = document.getElementById('ordersTableBody');
        if (!tbody) return;

        if (orders.length === 0) {
            const emptyText = this.lang === 'ua' ? 'Замовлень не знайдено' : 'Заказов не найдено';
            tbody.innerHTML = `<tr><td colspan="7" style="text-align:center; padding:20px; color:#64748b;">${emptyText}</td></tr>`;
            return;
        }

        // 1. Убираем статус "Необработанный" из списка
    // 1. Список "технических" статусов (как они в Базе Данных)
    const statusList = [
        'Необработанные', 'Принятие решения', 'Первый контакт',
        'Переговоры', 'Договор', 'Выполнение', 'Оплачено', 'Отменен', 'Планируется повторный звонок'
    ];

    // Определяем язык
    const isUA = this.lang === 'ua';

    // 2. Словарь перевода статусов для отображения
    const statusTranslate = {
        'Необработанные': 'Необроблені',
        'Принятие решения': 'Прийняття рішення',
        'Первый контакт': 'Перший контакт',
        'Переговоры': 'Переговори',
        'Договор': 'Договір',
        'Выполнение': 'Виконання',
        'Оплачено': 'Оплачено',
        'Отменен': 'Скасовано',
        'Планируется повторный звонок': 'Планується повторний дзвінок'
    };

    tbody.innerHTML = orders.map(order => {

        // --- ТОВАРЫ (Сделали шрифт крупнее) ---
        let itemsHtml = '';
        if(order.items && order.items.length > 0) {
             itemsHtml = order.items.map(i => {
                const imgUrl = i.image ? i.image : '';
                // Картинку чуть увеличим (50px)
                const imgTag = imgUrl
                    ? `<img src="${imgUrl}" style="width:50px; height:50px; object-fit:cover; border-radius:4px; border:1px solid #eee; flex-shrink:0;">`
                    : '<div style="width:50px; height:50px; background:#f1f5f9; border-radius:4px; flex-shrink:0;"></div>';

                return `<div style="display:flex; align-items:center; gap:12px; border-bottom:1px solid #f1f5f9; padding:8px 0;">
                    ${imgTag}
                    <div style="line-height:1.4; flex:1;">
                        <div style="font-size:15px; color:#1e293b;">${i.title}</div>
                        <div style="font-size:13px; color:#64748b; margin-top:2px;">
                            Арт: ${i.sku || '-'} |
                            <input type="number" value="${i.qty}" min="1"
                                   onchange="Admin.updateItemQty(${order.id}, ${i.id}, this.value)"
                                   style="width:45px; padding:2px; border:1px solid #cbd5e1; border-radius:4px; font-size:13px; text-align:center;"> шт.
                        </div>
                    </div>
                </div>`;
            }).join('');
        } else { itemsHtml = '<span style="color:#ccc;">—</span>'; }

        const commentHtml = order.comment ? `<div style="margin-top:8px; padding:10px; background:#fff7ed; border:1px solid #ffedd5; border-radius:4px; font-size:14px; color:#9a3412;">💬 ${window.escapeHTML(order.comment)}</div>` : '';

        // --- ДОСТАВКА (Перевод) ---
        const deliveryMap = {
            'np': isUA ? 'Нова Пошта (відділення)' : 'Новая Почта (отделение)',
            'np_currier': isUA ? "Нова Пошта (кур'єр)" : 'Новая Почта (курьер)',
            'np_poshtomat': isUA ? 'Нова Пошта (поштомат)' : 'Новая Почта (почтомат)',
            'up': isUA ? 'Укрпошта Стандарт' : 'Укрпочта Стандарт',
            'upe': isUA ? 'Укрпошта Експрес' : 'Укрпочта Экспресс',
            'pickup': isUA ? 'Самовивіз (м. Шостка)' : 'Самовывоз (г. Шостка)'
        };
        let deliveryName = deliveryMap[order.delivery] || order.delivery || '';

        // --- ОПЛАТА (Перевод) ---
        const payMap = {
            'cod': isUA ? 'Післяплата' : 'Наложенный платеж',
            'card_online': isUA ? 'Картка Visa/MasterCard' : 'Карта Visa/MasterCard',
            'iban': isUA ? 'За реквізитами (IBAN)' : 'По реквизитам (IBAN)',
            'seller_cashless': isUA ? 'Безготівковий (Юр. особи)' : 'Безналичный (Юр. лица)',
            'crypto': 'USDT (TRC-20)'
        };
        let payMethod = payMap[order.payment] || order.payment;

        // --- СТАТУСЫ (Перевод отображения) ---
        const options = statusList.map(st => {
            // value остается русским (для базы), а текст показываем переведенный
            const label = isUA ? (statusTranslate[st] || st) : st;
            return `<option value="${st}" ${order.status === st ? 'selected' : ''}>${label}</option>`;
        }).join('');

        // --- СБОРКА ТАБЛИЦЫ (Шрифты увеличены до 14-16px) ---
        return `
            <tr style="border-bottom:1px solid #e2e8f0;">
                <td style="vertical-align:top; padding:14px; font-size:15px;">
                    <strong>#${order.id}</strong>
                </td>

                <td style="vertical-align:top; padding:14px; font-size:14px;">
                    ${order.date.split(' ')[0]}
                    <div style="color:#64748b; margin-top:4px;">${order.date.split(' ')[1]}</div>
                </td>

                <td style="vertical-align:top; padding:14px;">
                    <div style="font-size:16px; color:#0f172a; margin-bottom:4px;">${order.name}</div>
                    <div style="font-size:14px; color:#64748b;">${order.phone}</div>
                </td>

                <td style="vertical-align:top; padding:10px;">${itemsHtml}${commentHtml}</td>

                <td style="vertical-align:top; padding:14px; font-size:16px;">
                    <strong>${order.total} ₴</strong>
                </td>

                <td style="vertical-align:top; padding:14px; font-size:14px;">
                    <div style="margin-bottom:6px; font-weight:500;">${deliveryName}</div>
                    <div style="color:#475569; margin-bottom:10px;">${order.address}</div>

                    <input type="text" placeholder="ТТН..." value="${order.ttn}"
                           onchange="Admin.saveTTN(${order.id}, this.value)"
                           style="width:100%; padding:8px; border:1px solid #cbd5e1; border-radius:6px; font-size:14px;">

                    <div style="margin-top:8px; color:#475569;">
                        ${payMethod} ${order.pay_status==='paid'?'<span style="color:green; font-weight:bold; margin-left:5px;">(Оплачено)</span>':''}
                    </div>
                </td>

                <td style="vertical-align:top; padding:14px;">
                    <select class="status-select" style="width:100%; padding:8px; font-size:14px;"
                            onchange="Admin.changeStatus(${order.id}, this.value)">
                        ${options}
                    </select>
                </td>
            </tr>`;
    }).join('');
    },

    changeStatus: async function(id, newStatus) {
        // ... (Без изменений, возьмите из старого файла) ...
        try { await fetch('/api/admin/order/status', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({id, status:newStatus}) }); console.log(`Order ${id} saved`); } catch(e){alert('Error');}
    },

    saveTTN: async function(id, val) {
        // ... (Без изменений) ...
        try { await fetch('/api/admin/order/ttn', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({id, ttn:val}) }); console.log('TTN saved'); } catch(e){alert('Error');}
    }
};

// === ЛОГИКА ТОВАРОВ ===
const AdminProducts = {
    currentTab: 'active',
    filterCat: '',
    filterDateFrom: '',
    filterDateTo: '',

    // Хранилище данных
    allLoadedProducts: [],
    searchQuery: '',

    sortField: 'def',
    sortDir: 'asc',

    categories: {},

    // Проверка, является ли файл видео (по расширению)
    isVideo: function(path) {
        if(!path) return false;
        const ext = path.split('.').pop().toLowerCase();
        return ['mp4', 'webm', 'mov', 'avi', 'mkv'].includes(ext);
    },

    init: function() {
        this.lang = document.documentElement.lang === 'uk' ? 'ua' : 'ru';
        if(window.location.pathname.includes('products')) {
            this.load();
        }
    },

    onSearchInput: function(val) {
        this.searchQuery = val.toLowerCase().trim();
        this.renderLocal();
    },

    filterTab: function(type) {
        this.currentTab = type;
        document.querySelectorAll('.tab-btn').forEach(btn => btn.classList.remove('active'));

        if (type === 'active') document.getElementById('tabActive').classList.add('active');
        if (type === 'hidden') document.getElementById('tabHidden').classList.add('active');
        if (type === 'deleted') document.getElementById('tabDeleted').classList.add('active');

        this.load();
    },

    applyFilter: function() {
        this.filterCat = document.getElementById('f_category').value;
        this.filterDateFrom = document.getElementById('f_date_from').value;
        this.filterDateTo = document.getElementById('f_date_to').value;
        this.load();
    },

    resetFilters: function() {
        // 1. Очищаем HTML-поля
        document.getElementById('f_category').value = '';
        document.getElementById('f_date_from').value = '';
        document.getElementById('f_date_to').value = '';
        const searchInput = document.querySelector('.filter-search');
        if(searchInput) searchInput.value = '';

        // 2. Сбрасываем внутренние переменные
        this.searchQuery = '';
        this.filterCat = ''; // <--- ИСПРАВЛЕНО (было filterCategory)
        this.filterDateFrom = '';
        this.filterDateTo = '';

        // 3. Сбрасываем сортировку к "по умолчанию"
        this.sortField = 'def';
        this.sortDir = 'asc';

        // 4. Перезагружаем таблицу
        this.updateSortIcons();
        this.load();
    },

    sortBy: function(field) {
        if (this.sortField === field) {
            this.sortDir = (this.sortDir === 'asc') ? 'desc' : 'asc';
        } else {
            this.sortField = field;
            this.sortDir = 'asc';
        }
        this.updateSortIcons();
        this.load();
    },

    updateSortIcons: function() {
        document.querySelectorAll('.data-table th').forEach(th => {
            th.classList.remove('sort-asc', 'sort-desc');
            if (th.dataset.sort === this.sortField) {
                th.classList.add(this.sortDir === 'asc' ? 'sort-asc' : 'sort-desc');
            }
        });
    },

    // Метод исправления раскладки (QWERTY -> ЙЦУКЕН)
    // Внутри объекта AdminProducts:

    fixLayout: function(str) {
        const replacer = {
            "q":"й", "w":"ц", "e":"у", "r":"к", "t":"е", "y":"н", "u":"г", "i":"ш", "o":"щ", "p":"з", "[":"х", "]":"ъ",
            "a":"ф", "s":"ы", "d":"в", "f":"а", "g":"п", "h":"р", "j":"о", "k":"л", "l":"д", ";":"ж", "'":"э",
            "z":"я", "x":"ч", "c":"с", "v":"м", "b":"и", "n":"т", "m":"ь", ",":"б", ".":"ю", "/":".", "`": "ё",
            "Q":"Й", "W":"Ц", "E":"У", "R":"К", "T":"Е", "Y":"Н", "U":"Г", "I":"Ш", "O":"Щ", "P":"З", "{":"Х", "}":"Ъ",
            "A":"Ф", "S":"Ы", "D":"В", "F":"А", "G":"П", "H":"Р", "J":"О", "K":"Л", "L":"Д", ":":"Ж", '"':"Э",
            "Z":"Я", "X":"Ч", "C":"С", "V":"М", "B":"И", "N":"Т", "M":"Ь", "<":"Б", ">":"Ю", "?":",", "~":"Ё"
        };

        // Используем new RegExp для надежности
        // Мы ищем все английские буквы и спецсимволы раскладки
        const reg = new RegExp("[a-zA-Z\\[\\];',./`{}|:\"<>?~]", "g");

        return str.replace(reg, function (x) {
            // Если замены нет, возвращаем как было
            return replacer[x] || replacer[x.toLowerCase()] || x;
        });
    },

    updateCharCount: function(el) {
        if (!el) return;
        const counter = document.getElementById('counter_' + el.id);
        if (counter) {
            const currentLength = el.value.length;
            const maxLength = el.getAttribute('maxlength') || 250;
            counter.textContent = `${currentLength} / ${maxLength}`;

            // Если нужно, чтобы при приближении к лимиту текст краснел:
            if (currentLength >= maxLength) {
                counter.style.color = '#ef4444'; // Красный
            } else {
                counter.style.color = '#64748b'; // Стандартный серый
            }
        }
    },

    saveOrder: async function() {
        const tbody = document.getElementById('productsTableBody');
        // Берем ВСЕ строки таблицы (и товары, и заголовки категорий)
        const allRows = Array.from(tbody.children);

        let currentCatSlug = null;
        const payload = [];

        allRows.forEach(row => {
            // Если это строка-заголовок категории — запоминаем, в какой мы теперь секции
            if (row.classList.contains('tr-category')) {
                currentCatSlug = row.getAttribute('data-cat');
            }
            // Если это товар — записываем его ID и текущую категорию
            else if (row.hasAttribute('data-id')) {
                const pid = row.getAttribute('data-id');
                // Добавляем в список на отправку
                payload.push({
                    id: pid,
                    cat: currentCatSlug // Присваиваем товару категорию заголовка, под которым он стоит
                });
            }
        });

        // Отправляем на сервер новый формат данных
        try {
            await fetch('/api/admin/reorder', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({ items: payload }) // Шлем items, а не ids
            });
            // console.log('Порядок и категории сохранены');
        } catch(e) { console.error(e); }
    },

    load: async function() {
        const tbody = document.getElementById('productsTableBody');
        if(tbody) tbody.innerHTML = '<tr><td colspan="9" style="text-align:center;">Загрузка...</td></tr>';

        const params = new URLSearchParams({
            show_deleted: this.currentTab === 'deleted' ? '1' : '0',
            category: this.filterCat,
            date_from: this.filterDateFrom,
            date_to: this.filterDateTo,
            sort_by: this.sortField,
            sort_dir: this.sortDir
        });

        try {
            const res = await fetch(`/api/admin/products?${params.toString()}`);
            const data = await res.json();
            if(data.success) {
                this.allLoadedProducts = data.products;
                this.renderLocal();
            }
        } catch(e) { console.error(e); }
    },

    renderLocal: function() {
        let list = this.allLoadedProducts;

        if (this.currentTab === 'hidden') {
            // Показываем ТОЛЬКО скрытые позиции
            list = list.filter(p => p.is_visible === 0 || p.is_visible === false);
        }

        if (this.searchQuery) {
            // 1. Исходный запрос (маленькими)
            const query = this.searchQuery.toLowerCase();

            // 2. Исправленный запрос (маленькими)
            // ВАЖНО: сначала исправляем раскладку оригинала, потом lowercase
            // Потому что <kjr превратится в Блок, а нам нужно блок.
            const fixedQuery = this.fixLayout(this.searchQuery).toLowerCase();

            // ДЛЯ ОТЛАДКИ (Нажмите F12 в браузере -> Console, и введите что-то в поиск)
            console.log(`Ищем: "${query}" или "${fixedQuery}"`);

            list = list.filter(p => {
                const nameRu = (p.title_ru || '').toLowerCase();
                const nameUa = (p.title_ua || '').toLowerCase();
                const sku = (p.sku || '').toLowerCase();

                return nameRu.includes(query) ||
                       nameUa.includes(query) ||
                       sku.includes(query) ||
                       nameRu.includes(fixedQuery) ||
                       nameUa.includes(fixedQuery);
            });
        }
        this.render(list);
    },

    // Функция сворачивания/разворачивания
    toggleCategory: function(catId) {
        // Находим все строки товаров этой категории
        const rows = document.querySelectorAll(`.cat-group-${catId}`);
        const headerBtn = document.getElementById(`btn-cat-${catId}`);

        let isHidden = false;
        rows.forEach(row => {
            if (row.style.display === 'none') {
                row.style.display = ''; // Показываем
                isHidden = false;
            } else {
                row.style.display = 'none'; // Скрываем
                isHidden = true;
            }
        });

        // Крутим стрелочку
        if(headerBtn) {
            if(isHidden) headerBtn.classList.add('cat-collapsed');
            else headerBtn.classList.remove('cat-collapsed');
        }
    },

    render: function(list) {
        const counterEl = document.getElementById('productsCounter');
        if(counterEl) {
            // Пишем просто число или "Активно: N"
            const isUA = this.lang === 'ua';
            const text = isUA ? `(Всього: ${list.length})` : `(Всего: ${list.length})`;
            counterEl.textContent = text;
        }

        const tbody = document.getElementById('productsTableBody');
        if (!tbody) return;

        if (list.length === 0) {
            tbody.innerHTML = `<tr><td colspan="9" style="text-align:center; padding:20px; color:#64748b;">${this.lang==='ua'?'Товарів не знайдено':'Товаров не найдено'}</td></tr>`;
            return;
        }

        // Словари для заголовков категорий
        const catMap = {
            'solder': this.lang==='ua'?'Паяльне обладнання':'Паяльное оборудование',
            'meas': this.lang==='ua'?'Вимірювальні прилади':'Измерительные приборы',
            'osc': this.lang==='ua'?'Осцилографи':'Осциллографы',
            'prog': this.lang==='ua'?'Програматори':'Программаторы',
            'repair': this.lang==='ua'?'Інструменти':'Инструменты',
            'consum': this.lang==='ua'?'Витратні матеріали':'Расходные материалы',
            'rmods': this.lang==='ua'?'Модулі':'Модули',
            'rparts': this.lang==='ua'?'Радіодеталі':'Радиодетали',
            'psu': this.lang==='ua'?'Джерела живлення':'Источники питания',
            'cables': this.lang==='ua'?'Кабелі':'Кабели'
        };

        const isUA = document.documentElement.lang === 'uk';
        // Группируем только если сортировка "По умолчанию" и нет поиска
        const isGrouped = (this.sortField === 'def' && !this.searchQuery);

        let lastCategory = null;
        let html = '';

        list.forEach(p => {
            // Рисуем заголовок категории (сворачиваемый)
            if (isGrouped && p.category !== lastCategory) {
                const categoryData = (typeof AdminCats !== 'undefined' && AdminCats.allCats)
                    ? AdminCats.allCats.find(c => c.slug === p.category)
                    : null;

                const catName = categoryData
                    ? (isUA ? (categoryData.title_ua || categoryData.title_ru) : categoryData.title_ru)
                    : p.category;

                const catImg = (categoryData && categoryData.image_url)
                    ? `<img src="${categoryData.image_url}" style="width:24px; height:24px; object-fit:contain; margin-right:8px; vertical-align:middle; background:#fff; border-radius:3px;">`
                    : '';

                html += `
                <tr class="tr-category" data-cat="${p.category}" style="cursor:pointer; background:#e2e8f0;" onclick="AdminProducts.toggleCategory('${p.category}')" id="btn-cat-${p.category}">
                    <td colspan="9" style="padding:10px 15px; font-weight:800; color:#0f172a; text-transform:uppercase;">
                        <span class="cat-arrow" style="display:inline-block; transition:transform 0.2s; margin-right:8px;">▼</span> ${catImg} ${catName}
                    </td>
                </tr>`;
                lastCategory = p.category;
            }

            const img = (p.images && p.images[0]) ? p.images[0] : '';
            const imgTag = img
                ? `<img src="${img}" style="width:40px;height:40px;object-fit:contain;border:1px solid #eee;border-radius:4px;">`
                : '<div style="width:40px;height:40px;background:#f1f5f9;border-radius:4px;"></div>';

            const stockBadge = p.in_stock
                ? '<span class="badge badge-ok">✔</span>'
                : '<span class="badge badge-hidden" style="color:#ef4444; background:#fef2f2;">✖</span>';

            const visibleBadge = p.is_visible ?
                `<span class="badge badge-ok">${isUA ? 'Опубліковано' : 'Опубликовано'}</span>` :
                `<span class="badge badge-hidden">${isUA ? 'Приховано' : 'Скрыто'}</span>`;

            const displayTitle = isUA ? (p.title_ua || p.title_ru) : p.title_ru;

            const unitLabel = (p.unit_type === 'set') ? 'комплект.' : 'шт.';

            let actionsHtml = '';
            if (this.currentTab === 'deleted') {
                 actionsHtml = `<button class="btn-icon" title="Восстановить" onclick="AdminProducts.restore(${p.id})">♻️</button>`;
            } else {
                // ПЕРЕТАСКИВАНИЕ:
                // Добавляем ручку, только если сортировка "По умолчанию" (def) и нет поиска
                let dragHandle = '';
                if (isGrouped) {
                    // class="drag-handle" - за это будем хватать
                    dragHandle = `<div class="btn-icon drag-handle" style="cursor:grab; background:#f8fafc;" title="Перетащить">:::</div>`;
                }

                const pJson = encodeURIComponent(JSON.stringify(p));

                actionsHtml = `
                     ${dragHandle}
                     <button class="btn-icon" title="Копировать" onclick="AdminProducts.copy(${p.id})">📄</button>
                     <button class="btn-icon" title="Скрыть/Показать" onclick="AdminProducts.toggleVisibility(${p.id}, ${p.is_visible})">${p.is_visible ? '👁️' : '🙈'}</button>
                     <button class="btn-icon" title="Редактировать" onclick="AdminProducts.openModalById(${p.id})">✏️</button>
                     <button class="btn-icon red" title="Удалить" onclick="AdminProducts.delete(${p.id})">🗑️</button>
                `;
            }

            // Чекбокс витрины
            const indexCheckbox = this.currentTab === 'deleted' ? '' :
                `<input type="checkbox" ${p.on_index ? 'checked' : ''}
                  style="cursor:pointer; width:16px; height:16px;"
                  onchange="AdminProducts.toggleIndex(${p.id}, this.checked)">`;

            // Подкатегория (если есть)
            let subCatHtml = '';
            if (p.subcategory) {
                subCatHtml = `<div style="font-size:11px; color:#64748b; margin-top:2px;">${isUA?'Підкатегорія':'Подкатегория'}: ${p.subcategory}</div>`;
            }

            // ВАЖНО: Добавляем класс cat-group-КАТЕГОРИЯ для работы сворачивания
            const rowClass = isGrouped ? `cat-group-${p.category}` : '';

            html += `
            <tr class="${rowClass}" data-id="${p.id}" style="border-bottom:1px solid #f1f5f9;">
                <td style="padding:10px;">${imgTag}</td>
                <td style="padding:10px;">
                    <div style="font-weight:600; font-size:14px;">${displayTitle}</div>
                    ${subCatHtml}
                    <div style="font-size:12px; color:#64748b;">SKU: ${p.sku || '-'}</div>
                </td>
                <td style="padding:10px; font-size:13px; color:#64748b;">${catMap[p.category] || this.categories[p.category] || p.category}</td>
                <td style="padding:10px; font-weight:700;">${parseFloat(p.price).toFixed(2)} ₴</td>
                <td style="padding:10px;"><b>${p.qty_stock || 0}</b> ${unitLabel}</td>
                <td style="padding:10px;">${stockBadge}</td>
                <td style="padding:10px; font-size:13px; color:#64748b;">${p.created_at ? p.created_at.split(' ')[0] : '-'}</td>

                <td style="text-align:center;">${indexCheckbox}</td>

                <td style="padding:10px;">${visibleBadge}</td>
                <td style="text-align:right; padding:10px;">
                    <div class="action-group">
                        ${actionsHtml}
                    </div>
                </td>
            </tr>
            `;
        });

        tbody.innerHTML = html;

        if (isGrouped) {
            if (this.sortableInstance) this.sortableInstance.destroy(); // Убиваем старый, если был

            this.sortableInstance = new Sortable(tbody, {
                handle: '.drag-handle', // Тянуть можно только за ручку :::
                animation: 150,
                ghostClass: 'sortable-ghost', // Класс для элемента в полете
                onEnd: function (evt) {
                    // Когда бросили - собираем новый порядок
                    AdminProducts.saveOrder();
                }
            });
        }
    },

    // === НОВАЯ ФУНКЦИЯ КОПИРОВАНИЯ ===
    copy: function(id) {
        // Находим товар в памяти
        const original = this.allLoadedProducts.find(p => p.id === id);
        if (!original) return;

        // Создаем копию объекта (через JSON, чтобы разорвать ссылки)
        const copyData = JSON.parse(JSON.stringify(original));

        // Очищаем ID, чтобы сервер создал новый
        copyData.id = null;

        // Опционально: можно добавить пометку в название, чтобы не путаться
        copyData.title_ru += ' (Копия)';
        if(copyData.title_ua) copyData.title_ua += ' (Копія)';
        copyData.sku += '-COPY';

        // Открываем модалку с этими данными
        this.openModal(copyData);
    },

    // === СИНХРОНИЗАЦИЯ С KEEPINCRM ===
    syncCrm: async function() {
        const isUA = this.lang === 'ua';
        const msg = isUA
            ? 'Синхронізувати ціни та залишки з KeepinCRM?\nЦе оновить товари за збігом Артикулу (SKU).'
            : 'Синхронизировать цены и остатки из KeepinCRM?\nЭто обновит товары по совпадению Артикула (SKU).';

        if(!confirm(msg)) return;

        // Ищем кнопку, чтобы показать анимацию загрузки
        const btn = document.querySelector('button[onclick="AdminProducts.syncCrm()"]');
        const oldText = btn ? btn.textContent : '';

        if(btn) {
            btn.textContent = '⏳...';
            btn.disabled = true;
        }

        try {
            const res = await fetch('/api/admin/sync_keepincrm', { method: 'POST' });
            const data = await res.json();

            if(btn) {
                btn.textContent = oldText;
                btn.disabled = false;
            }

            if(data.success) {
                alert(data.message); // Покажет, сколько товаров обновлено
                this.load(); // Перезагружаем таблицу, чтобы увидеть новые цены/остатки
            } else {
                alert('Ошибка: ' + (data.error || 'Неизвестная ошибка'));
            }
        } catch(e) {
            console.error(e);
            alert('Ошибка сети / Server Error');
            if(btn) {
                btn.textContent = oldText;
                btn.disabled = false;
            }
        }
    },

    // === НОВАЯ ФУНКЦИЯ ГАЛОЧКИ ВИТРИНЫ ===
    toggleIndex: async function(id, isChecked) {
        try {
            await fetch('/api/admin/product/index', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({id: id, on_index: isChecked ? 1 : 0})
            });
            // Не перезагружаем таблицу полностью, чтобы не сбивать фокус, но обновляем данные в памяти
            const p = this.allLoadedProducts.find(x => x.id === id);
            if(p) p.on_index = isChecked ? 1 : 0;
        } catch(e) {
            console.error(e);
            alert('Ошибка связи с сервером');
        }
    },

    move: async function(id, direction) {
        try {
            const res = await fetch('/api/admin/product/move', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({id: id, direction: direction})
            });
            const data = await res.json();
            if(data.success) this.load();
        } catch(e) { console.error(e); }
    },

    // === 1. ОТКРЫТИЕ МОДАЛКИ (Заполнение полей) ===
    openModal: function(pEncoded) {
        const product = (typeof pEncoded === 'object') ? pEncoded :
                        (pEncoded ? JSON.parse(decodeURIComponent(pEncoded)) : null);
        const modal = document.getElementById('productModal');
        const title = document.getElementById('modalTitle');
        const form = document.getElementById('productForm');
        if(!modal) return;

        form.reset();

        // 1. СНАЧАЛА открываем модалку, чтобы элементы появились в DOM
        modal.classList.add('active');

        // Очищаем фото
        document.getElementById('path_main').value = '';
        document.getElementById('preview_main').style.display = 'none';
        document.getElementById('placeholder_main').style.display = 'block';
        document.getElementById('gallery_container').innerHTML = '';

        const descRu = product ? (product.description_ru || product.description || '') : '';
        const descUa = product ? (product.description_ua || product.description || '') : '';

        // 2. Даем браузеру 50мс на отрисовку модалки, затем инициализируем CKEditor и заполняем текст
        setTimeout(() => {
            if (typeof CKEDITOR !== 'undefined') {
                if (!CKEDITOR.instances.p_desc_ru) {
                    CKEDITOR.replace('p_desc_ru');
                }
                if (!CKEDITOR.instances.p_desc_ua) {
                    CKEDITOR.replace('p_desc_ua');
                }

                // Устанавливаем данные после полной инициализации
                if (CKEDITOR.instances.p_desc_ru) CKEDITOR.instances.p_desc_ru.setData(descRu);
                if (CKEDITOR.instances.p_desc_ua) CKEDITOR.instances.p_desc_ua.setData(descUa);
            } else {
                document.getElementById('p_desc_ru').value = descRu;
                document.getElementById('p_desc_ua').value = descUa;
            }
        }, 50);

        if (product) {
            title.textContent = product.id ? (this.lang==='ua'?'Редагування':'Редактирование') : (this.lang==='ua'?'Створення копії':'Создание копии');
            document.getElementById('p_id').value = product.id || '';

            if (product.id) {
                this.loadRelatedProducts(product.id);
            } else {
                document.getElementById('selectedRelatedList').innerHTML = '<small class="text-muted">Сначала сохраните товар...</small>';
            }

            document.getElementById('p_title').value = product.title_ru || '';
            document.getElementById('p_title_ua').value = product.title_ua || product.title_ru || '';
            document.getElementById('p_sku').value = product.sku || '';
            document.getElementById('p_price').value = product.price || '';
            document.getElementById('p_qty_stock').value = product.qty_stock || 0;
            document.getElementById('p_unit').value = product.unit_type || 'pcs';
            document.getElementById('p_category').value = product.category || '';
            document.getElementById('p_stock').value = product.in_stock ?? 1;
            document.getElementById('p_brand').value = product.brand || '';
            document.getElementById('p_on_index').checked = (product.on_index == 1);

            // Функция для удаления HTML-тегов для SEO
            const stripHTML = (html) => {
                const tmp = document.createElement("DIV");
                tmp.innerHTML = html;
                return (tmp.textContent || tmp.innerText || "").trim().replace(/\s+/g, ' ');
            };

            const autoSeoDescRu = stripHTML(descRu).substring(0, 240);
            const autoSeoDescUa = stripHTML(descUa).substring(0, 240);

            document.getElementById('p_seo_title').value = product.seo_title || product.title_ru || '';
            document.getElementById('p_seo_title_ua').value = product.seo_title_ua || product.title_ua || product.title_ru || '';
            document.getElementById('p_seo_desc').value = product.seo_description || autoSeoDescRu;
            document.getElementById('p_seo_desc_ua').value = product.seo_description_ua || autoSeoDescUa || autoSeoDescRu;

            // Инициализируем счетчики при открытии модалки
            this.updateCharCount(document.getElementById('p_seo_title'));
            this.updateCharCount(document.getElementById('p_seo_title_ua'));
            this.updateCharCount(document.getElementById('p_seo_desc'));
            this.updateCharCount(document.getElementById('p_seo_desc_ua'));

            // Загрузка фото/видео
            if(product.images && product.images.length > 0) {
                 const mainImg = product.images[0];
                 if(mainImg) {
                     document.getElementById('path_main').value = mainImg;
                     const previewImg = document.getElementById('preview_main');
                     const container = previewImg.parentElement;

                     let mediaHtml = '';
                     if (this.isVideo(mainImg)) {
                         mediaHtml = `<video id="preview_main" src="${mainImg}" style="width:100%; height:100%; object-fit:contain; display:block;" controls muted></video>`;
                     } else {
                         mediaHtml = `<img id="preview_main" src="${mainImg}" style="width:100%; height:100%; object-fit:contain; display:block;">${this.renderEyeButtonHtml(mainImg)}`;
                     }
                     container.innerHTML = mediaHtml + `<span id="placeholder_main" style="display:none; font-size:11px; color:#94a3b8; text-align:center;">Нет фото</span>`;
                 }

                 for(let i = 1; i < product.images.length; i++) {
                     this.addGalleryItem(product.images[i]);
                 }
            }
        } else {
            title.textContent = this.lang==='ua'?'Новий товар':'Новый товар';
            document.getElementById('p_id').value = '';
            document.getElementById('p_on_index').checked = false;
            // Очищаем список для нового товара
            document.getElementById('selectedRelatedList').innerHTML = '<small class="text-muted">Сначала сохраните товар, чтобы добавлять сопутствующие.</small>';
        }

        // Обновляем счетчики SEO в самом конце, чтобы они учли очистку формы или новые данные
        setTimeout(() => {
            ['p_seo_title', 'p_seo_title_ua', 'p_seo_desc', 'p_seo_desc_ua'].forEach(id => {
                const el = document.getElementById(id);
                if (el) this.updateCharCount(el);
            });
        }, 100);

    },

    // Новая функция
    openModalById: function(id) {
        // Находим товар по ID в массиве, который мы уже скачали ранее
        const product = this.allLoadedProducts.find(p => p.id == id);
        if (product) {
            this.openModal(product); // Вызываем основную функцию, передавая объект
        }
    },

    // === 2. СОХРАНЕНИЕ ===
    save: async function() {
        const pid = document.getElementById('p_id').value;

        // Собираем фото: Сначала главное, потом все из галереи
        const mainPath = document.getElementById('path_main').value;
        const galleryPaths = Array.from(document.querySelectorAll('.gallery-item-path')).map(input => input.value);

        let allImages = [];
        if(mainPath) allImages.push(mainPath);
        allImages = allImages.concat(galleryPaths);

        const data = {
            id: pid ? pid : null,
            title_ru: document.getElementById('p_title').value,
            title_ua: document.getElementById('p_title_ua').value,
            sku: document.getElementById('p_sku').value,
            price: document.getElementById('p_price').value,
            qty_stock: document.getElementById('p_qty_stock').value,
            unit_type: document.getElementById('p_unit').value,
            category: document.getElementById('p_category').value,
            in_stock: document.getElementById('p_stock').value,
            brand: document.getElementById('p_brand').value,
            description_ru: (typeof CKEDITOR !== 'undefined' && CKEDITOR.instances.p_desc_ru) ? CKEDITOR.instances.p_desc_ru.getData() : document.getElementById('p_desc_ru').value,
            description_ua: (typeof CKEDITOR !== 'undefined' && CKEDITOR.instances.p_desc_ua) ? CKEDITOR.instances.p_desc_ua.getData() : document.getElementById('p_desc_ua').value,
            on_index: document.getElementById('p_on_index').checked ? 1 : 0,

            // Новые поля
            seo_title: document.getElementById('p_seo_title').value,
            seo_title_ua: document.getElementById('p_seo_title_ua').value,

            seo_description: document.getElementById('p_seo_desc').value,
            seo_description_ua: document.getElementById('p_seo_desc_ua').value,

            images: allImages
        };

        const res = await fetch('/api/admin/product/save', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify(data)
        });
        const result = await res.json();
        if(result.success) {
            // === ДОБАВЛЕНО: Сохранение привязок сопутствующих товаров ===
            const savedProductId = result.id || pid;
            if (savedProductId) {
                await this.saveRelatedProducts(savedProductId);
            }
            // ==========================================================

            this.closeModal();
            this.load();
        }
        else { alert('Ошибка сохранения'); }
    },

    // === 3. ЗАГРУЗКА ГЛАВНОГО ФОТО ===
    uploadSingle: async function(input) {
        if (!input.files || !input.files[0]) return;
        const formData = new FormData();
        formData.append('file', input.files[0]);

        try {
            const res = await fetch('/api/admin/upload', { method: 'POST', body: formData });

            if (res.status === 413) {
                alert(this.lang === 'ua' ? 'Файл занадто великий! Максимум 10 МБ.' : 'Файл слишком большой! Максимум 10 МБ.');
                input.value = ''; // Сбрасываем инпут
                return;
            }

            const data = await res.json();
            if(data.success) {
                document.getElementById('path_main').value = data.path;

                // Логика отображения (Видео или Фото)
                const container = document.getElementById('placeholder_main').parentElement;
                // Ищем или создаем элемент
                const isVid = this.isVideo(data.path);

                // Очищаем контейнер (там был img#preview_main и span#placeholder)
                // Но нам нужно сохранить структуру для чистоты, или просто перезаписать

                let html = '';
                if(isVid) {
                    html = `<video src="${data.path}" style="width:100%; height:100%; object-fit:contain;" controls autoplay muted></video>`;
                } else {
                    html = `<img id="preview_main" src="${data.path}" style="width:100%; height:100%; object-fit:contain;">${this.renderEyeButtonHtml(data.path)}`;
                }

                // Добавляем плейсхолдер (скрытый), чтобы структура не ломалась при следующем открытии
                html += `<span id="placeholder_main" style="display:none; font-size:11px; color:#94a3b8; text-align:center;">Нет фото</span>`;

                container.innerHTML = html;

            } else { alert('Ошибка: ' + data.error); }
        } catch(e) { console.error(e); }
        input.value = ''; // Сброс, чтобы можно было перезалить тот же файл
    },

    // === 4. ЗАГРУЗКА ГАЛЕРЕИ ===
    uploadGallery: async function(input) {
        if (!input.files || input.files.length === 0) return;

        for (let i = 0; i < input.files.length; i++) {
            const formData = new FormData();
            formData.append('file', input.files[i]);
            try {
                const res = await fetch('/api/admin/upload', { method: 'POST', body: formData });
                const data = await res.json();
                if(data.success) {
                    this.addGalleryItem(data.path);
                }
            } catch(e) { console.error(e); }
        }
        // Очищаем инпут, чтобы можно было загрузить те же файлы снова
        input.value = '';
    },

    // Вспомогательная: рисует квадратик фото или видео в галерее
    addGalleryItem: function(path) {
        const container = document.getElementById('gallery_container');
        const div = document.createElement('div');
        div.style.cssText = 'position:relative; width:60px; height:60px; border:1px solid #ddd; border-radius:4px; background:#f8fafc; overflow:hidden;';

        let mediaHtml = '';
        let eyeHtml = '';

        if (this.isVideo(path)) {
            // Если видео — показываем тег video
            mediaHtml = `<video src="${path}" style="width:100%; height:100%; object-fit:cover;" muted></video>
                         <div style="position:absolute; top:0; left:0; width:100%; height:100%; display:flex; align-items:center; justify-content:center; pointer-events:none;">
                            <span style="color:white; font-size:20px; text-shadow:0 0 5px black;">▶</span>
                         </div>`;
        } else {
            // Если фото
            mediaHtml = `<img src="${path}" style="width:100%; height:100%; object-fit:cover;">`;
            eyeHtml = this.renderEyeButtonHtml(path);
        }

        div.innerHTML = `
            ${mediaHtml}
            ${eyeHtml}
            <input type="hidden" class="gallery-item-path" value="${path}">
            <button type="button" onclick="this.parentElement.remove()"
                    style="position:absolute; top:0px; right:0px; background:rgba(239, 68, 68, 0.9); color:white; border:none; width:18px; height:18px; font-size:14px; line-height:1; cursor:pointer; display:flex; align-items:center; justify-content:center;">×</button>
        `;
        container.appendChild(div);
    },

    uploadImage: async function(input) {
        if (!input.files || !input.files[0]) return;
        const formData = new FormData();
        formData.append('file', input.files[0]);
        try {
            const res = await fetch('/api/admin/upload', { method: 'POST', body: formData });
            const data = await res.json();
            if(data.success) {
                document.getElementById('p_image_path').value = data.path;
                document.getElementById('img_preview').src = data.path;
                document.getElementById('img_preview').style.display = 'block';
            } else { alert('Ошибка загрузки: ' + data.error); }
        } catch(e) { console.error(e); alert('Ошибка сети'); }
    },

    toggleVisibility: async function(id, currentStatus) {
        await fetch('/api/admin/product/visibility', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({id: id, is_visible: currentStatus ? 0 : 1})
        });
        this.load();
    },

    delete: async function(id) {
        if(!confirm('Переместить товар в корзину?')) return;
        try {
            await fetch('/api/admin/product/delete', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({id: id})
            });
            this.load();
        } catch(e) { alert('Ошибка сети'); }
    },

    restore: async function(id) {
        if(!confirm('Восстановить товар?')) return;
        try {
            await fetch('/api/admin/product/restore', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({id: id})
            });
            this.load();
        } catch(e) { alert('Ошибка сети'); }
    },

    // --- ЛАЙТБОКС ПРОСМОТРА ФОТО ---
    openPhotoPreview: function(src) {
        if (!src) return;
        const modal = document.getElementById('photoLightboxModal');
        const img = document.getElementById('photoLightboxImg');
        if (!modal || !img) return;
        img.src = src;
        modal.style.display = 'flex';
    },

    closePhotoPreview: function() {
        const modal = document.getElementById('photoLightboxModal');
        const img = document.getElementById('photoLightboxImg');
        if (modal) modal.style.display = 'none';
        if (img) img.src = '';
    },

    renderEyeButtonHtml: function(src) {
        if (!src) return '';
        const titleText = this.lang === 'ua' ? 'Переглянути фото' : 'Посмотреть фото';
        const encodedSrc = encodeURIComponent(src);
        return `
            <button type="button"
                    class="admin-photo-eye-btn"
                    title="${titleText}"
                    onclick="event.preventDefault(); event.stopPropagation(); AdminProducts.openPhotoPreview(decodeURIComponent('${encodedSrc}'))">
                <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                    <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"></path>
                    <circle cx="12" cy="12" r="3"></circle>
                </svg>
            </button>
        `;
    },

    closeModal: function() {
        const modal = document.getElementById('productModal');
        if(modal) modal.classList.remove('active');

        if (typeof CKEDITOR !== 'undefined') {
            if (CKEDITOR.instances.p_desc_ru) CKEDITOR.instances.p_desc_ru.destroy();
            if (CKEDITOR.instances.p_desc_ua) CKEDITOR.instances.p_desc_ua.destroy();
        }
    }
};

// === АВТО-ПОДСВЕТКА МЕНЮ ===
document.addEventListener('DOMContentLoaded', () => {
    const currentPath = window.location.pathname; // Например: "/admin/ru/products"
    const menuLinks = document.querySelectorAll('.nav-links a');

    menuLinks.forEach(link => {
        // 1. Сначала убираем "active" у всех (на всякий случай)
        link.classList.remove('active');

        // 2. Получаем ссылку из кнопки
        const href = link.getAttribute('href');

        // 3. Если ссылка не пустая (не #) и она есть в текущем адресе
        if (href && href !== '#' && currentPath.includes(href)) {
            link.classList.add('active');
        }
    });
});

// === УПРАВЛЕНИЕ ВИТРИНОЙ (ОБЗОР) ===
const AdminShowcase = {
    items: [],

    init: function() {
        if (!document.getElementById('showcaseContainer')) return;
        this.load();
    },

    load: async function() {
        const container = document.getElementById('showcaseContainer');
        container.innerHTML = '<div style="text-align:center; padding:20px;">Загрузка...</div>';

        try {
            const res = await fetch('/api/admin/products?sort_by=def&sort_dir=asc');
            const data = await res.json();
            if (data.success) {
                // Берем только те, что on_index == 1 И есть в наличии
                this.items = data.products.filter(p => p.on_index == 1 && p.in_stock == 1);

                // Сортируем по цене (от большей к меньшей)
                this.items.sort((a, b) => parseFloat(b.price || 0) - parseFloat(a.price || 0));

                this.render();
            }
        } catch(e) { console.error(e); }
    },

    render: function() {
        const container = document.getElementById('showcaseContainer');
        const isUA = document.documentElement.lang === 'uk';

        if(this.items.length === 0) {
            container.innerHTML = `<div style="text-align:center; padding:20px;">${isUA?'Немає товарів на вітрині (або їх немає в наявності)':'Нет товаров на витрине (или их нет в наличии)'}</div>`;
            return;
        }

        container.innerHTML = this.items.map((p) => {
            const img = (p.images && p.images[0]) ? p.images[0] : '';
            const title = isUA ? (p.title_ua || p.title_ru) : p.title_ru;

            return `
            <div class="showcase-item" data-id="${p.id}">
                <img src="${img || '/assets/no-photo.png'}" class="item-img">
                <div class="item-info">
                    <div class="item-title">${title}</div>
                    <div class="item-sku">SKU: ${p.sku} | ${p.price} ₴</div>
                </div>
            </div>
            `;
        }).join('');
    }
};

// === УПРАВЛЕНИЕ КАТЕГОРИЯМИ ===
const AdminCats = {
    allCats: [],
    lang: 'ru', // Устанавливаем по умолчанию

    init: function() {
        // Определяем язык по тегу <html> (uk) или по URL
        this.lang = document.documentElement.lang === 'uk' || window.location.pathname.includes('/ua/') ? 'ua' : 'ru';
        this.load();
    },

    load: async function() {
        try {
            const res = await fetch('/api/categories');
            const data = await res.json();
            if (data.success) {
                this.allCats = data.categories;
                this.renderTree();
                this.updateSelects(); // Обновляем выпадающие списки (в товарах и в редакторе категорий)
            }
        } catch(e) { console.error(e); }
    },

    // Рисуем список для управления
    renderTree: function() {
        const container = document.getElementById('catsList');
        if (!container) return;

        const isUA = this.lang === 'ua';
        // 1. Корневые категории
        const roots = this.allCats.filter(c => !c.parent_slug);

        let html = '';
        roots.forEach(root => {
            const rootName = isUA ? (root.title_ua || root.title_ru) : root.title_ru;
            // 2. Подкатегории (уровень 2)
            const childs = this.allCats.filter(c => c.parent_slug === root.slug);

            html += `
            <div class="cat-item-row" data-id="${root.id}" style="border:1px solid #e2e8f0; background:#fff; margin-bottom:10px; border-radius:6px; overflow:hidden;">
                <div style="padding:10px; display:flex; justify-content:space-between; align-items:center; background:#f8fafc;">
                    <div style="display:flex; align-items:center; gap:10px;">
                        <span class="drag-handle-cat" style="cursor:grab; color:#94a3b8;">:::</span>
                        <strong style="font-size:15px;">${rootName}</strong>
                        <span style="font-size:11px; color:#94a3b8;">${root.slug}</span>
                    </div>
                    <div class="action-group">
                        <button class="btn-icon" onclick="AdminCats.openEditModal(${root.id})">✎</button>
                        <button class="btn-icon red" onclick="AdminCats.delete(${root.id})">🗑</button>
                    </div>
                </div>

                <div class="subcat-container" style="padding:5px 10px 10px 40px;">
                    ${childs.map(sub => {
                        const subName = isUA ? (sub.title_ua || sub.title_ru) : sub.title_ru;
                        // 3. Подподкатегории (уровень 3)
                        const subChilds = this.allCats.filter(c => c.parent_slug === sub.slug);

                        return `
                        <div style="margin-bottom:10px; border-bottom:1px solid #f1f5f9; padding-bottom:5px;">
                            <div class="subcat-row" data-id="${sub.id}" style="display:flex; justify-content:space-between; align-items:center;">
                                <div style="display:flex; align-items:center; gap:8px;">
                                    <span class="drag-handle-cat" style="cursor:grab; color:#ccc; font-size:12px;">::</span>
                                    <span style="font-weight:600;">${subName}</span>
                                </div>
                                <div class="action-group" style="scale:0.8;">
                                    <button class="btn-icon" onclick="AdminCats.openEditModal(${sub.id})">✎</button>
                                    <button class="btn-icon red" onclick="AdminCats.delete(${sub.id})">🗑</button>
                                </div>
                            </div>

                            <div style="padding-left:25px; margin-top:5px;">
                                ${subChilds.map(ss => {
                                    const ssName = isUA ? (ss.title_ua || ss.title_ru) : ss.title_ru;
                                    return `
                                    <div style="display:flex; justify-content:space-between; font-size:13px; padding:2px 0;">
                                        <span>└ ${ssName} <small style="color:#94a3b8">${ss.slug}</small></span>
                                        <div class="action-group" style="scale:0.7;">
                                            <button class="btn-icon" onclick="AdminCats.openEditModal(${ss.id})">✎</button>
                                            <button class="btn-icon red" onclick="AdminCats.delete(${ss.id})">🗑</button>
                                        </div>
                                    </div>`;
                                }).join('')}
                                <button onclick="AdminCats.openEditModal(null, '${sub.slug}')" style="background:none; border:none; color:#189BFF; font-size:11px; cursor:pointer; padding:0;">${isUA ? '+ Підпідрозділ' : '+ подподкатегория'}</button>
                            </div>
                        </div>`;
                    }).join('')}
                    <button onclick="AdminCats.openEditModal(null, '${root.slug}')" style="margin-top:5px; background:none; border:1px dashed #cbd5e1; color:#64748b; font-size:12px; padding:4px 10px; border-radius:4px; cursor:pointer;">${isUA ? '+ Підрозділ' : '+ Подкатегория'}</button>
                </div>
            </div>`;
        });
        container.innerHTML = html || (isUA ? 'Категорії не створені' : 'Категории не созданы');

        // 1. Сортировка РОДИТЕЛЕЙ (Уровень 1)
        new Sortable(container, {
            handle: '.drag-handle-cat',
            animation: 150,
            onEnd: () => AdminCats.saveOrder(container)
        });

        // 2. Сортировка ПОДКАТЕГОРИЙ (Уровень 2 внутри каждого родителя)
        document.querySelectorAll('.subcat-container').forEach(subContainer => {
            new Sortable(subContainer, {
                handle: '.drag-handle-cat',
                animation: 150,
                // Фильтруем, чтобы не захватывать кнопки и под-под-контейнеры при перетаскивании
                draggable: '.subcat-group, .subcat-row',
                onEnd: () => AdminCats.saveOrder(container) // Сохраняем общий порядок
            });
        });

        // 3. Сортировка ПОДПОДКАТЕГОРИЙ (Уровень 3)
        document.querySelectorAll('.sub-subcat-container').forEach(ssContainer => {
            new Sortable(ssContainer, {
                handle: '.drag-handle-cat',
                animation: 150,
                draggable: '.sub-subcat-row',
                onEnd: () => AdminCats.saveOrder(container)
            });
        });
    },

    // Обновляем <select> во всех формах (фильтры, создание товара)
    updateSelects: function() {
        const filterSel = document.getElementById('f_category');
        const productSel = document.getElementById('p_category');
        const parentSel = document.getElementById('c_parent');
        const isUA = this.lang === 'ua';

        let htmlOpts = `<option value="">${isUA ? '-- Оберіть --' : '-- Выберите --'}</option>`;
        let parentOpts = `<option value="">${isUA ? '-- Немає (Коренева) --' : '-- Нет (Корневая) --'}</option>`;

        this.allCats.filter(c => !c.parent_slug).forEach(root => {
            const rootName = isUA ? (root.title_ua || root.title_ru) : root.title_ru;
            htmlOpts += `<option value="${root.slug}" style="font-weight:bold;">${rootName}</option>`;
            parentOpts += `<option value="${root.slug}">${rootName}</option>`;

            this.allCats.filter(c => c.parent_slug === root.slug).forEach(sub => {
                const subName = isUA ? (sub.title_ua || sub.title_ru) : sub.title_ru;
                htmlOpts += `<option value="${sub.slug}">&nbsp;&nbsp;↳ ${subName}</option>`;
                parentOpts += `<option value="${sub.slug}">&nbsp;&nbsp;↳ ${subName}</option>`;

                // ТРЕТИЙ УРОВЕНЬ
                this.allCats.filter(c => c.parent_slug === sub.slug).forEach(ss => {
                    const ssName = isUA ? (ss.title_ua || ss.title_ru) : ss.title_ru;
                    htmlOpts += `<option value="${ss.slug}">&nbsp;&nbsp;&nbsp;&nbsp;↳ ${ssName}</option>`;
                    parentOpts += `<option value="${ss.slug}">&nbsp;&nbsp;&nbsp;&nbsp;↳ ${ssName}</option>`;
                });
            });
        });

        if(filterSel) filterSel.innerHTML = `<option value="">${isUA ? 'Всі категорії' : 'Все категории'}</option>` + htmlOpts;
        if(productSel) productSel.innerHTML = htmlOpts;
        if(parentSel) parentSel.innerHTML = parentOpts;

        // Обновляем словарь для таблицы
        if (typeof AdminProducts !== 'undefined') {
            AdminProducts.categories = {};
            this.allCats.forEach(c => {
                AdminProducts.categories[c.slug] = isUA ? (c.title_ua || c.title_ru) : c.title_ru;
            });
            if(document.getElementById('productsTableBody')) AdminProducts.renderLocal();
        }
    },

    openManager: function() {
        document.getElementById('catsModal').classList.add('active');
        this.load();
    },
    closeManager: function() {
        document.getElementById('catsModal').classList.remove('active');
        // Обновляем товары, вдруг названия поменялись
        if(typeof AdminProducts !== 'undefined') AdminProducts.load();
    },

    // Редактирование / Создание
    openEditModal: function(id, parentSlug = null) {
        const isUA = this.lang === 'ua';
        const modal = document.getElementById('catEditModal');
        const form = modal.querySelector('form');
        form.reset();

        document.getElementById('c_img_preview').style.display = 'none';
        document.getElementById('c_img_placeholder').style.display = 'block';
        document.getElementById('c_image_url').value = '';

        // Очищаем новые SEO-поля
        document.getElementById('c_seo_title_ru').value = '';
        document.getElementById('c_seo_title_ua').value = '';
        document.getElementById('c_seo_desc_ru').value = '';
        document.getElementById('c_seo_desc_ua').value = '';

        if (id) {
            const cat = this.allCats.find(c => c.id === id);
            document.getElementById('c_id').value = cat.id;
            document.getElementById('c_title_ru').value = cat.title_ru;
            document.getElementById('c_title_ua').value = cat.title_ua;
            document.getElementById('c_slug').value = cat.slug;
            document.getElementById('c_parent').value = cat.parent_slug || '';
            document.getElementById('c_image_url').value = cat.image_url || '';

            // Заполняем новые SEO-поля
            document.getElementById('c_seo_title_ru').value = cat.seo_title_ru || '';
            document.getElementById('c_seo_title_ua').value = cat.seo_title_ua || '';
            document.getElementById('c_seo_desc_ru').value = cat.seo_description_ru || '';
            document.getElementById('c_seo_desc_ua').value = cat.seo_description_ua || '';

            if(cat.image_url) {
                const img = document.getElementById('c_img_preview');
                img.src = cat.image_url;
                img.style.display = 'block';
                document.getElementById('c_img_placeholder').style.display = 'none';
            }
            document.getElementById('catModalTitle').textContent = isUA ? 'Редагування' : 'Редактирование';
        } else {
            document.getElementById('c_id').value = '';
            document.getElementById('c_parent').value = parentSlug || '';
            document.getElementById('catModalTitle').textContent = isUA ? 'Нова група' : 'Новая группа';
        }
        modal.classList.add('active');

        // Обновляем счетчики SEO для категорий
        setTimeout(() => {
            if (typeof AdminProducts !== 'undefined' && AdminProducts.updateCharCount) {
                ['c_seo_title_ru', 'c_seo_title_ua', 'c_seo_desc_ru', 'c_seo_desc_ua'].forEach(id => {
                    const el = document.getElementById(id);
                    if (el) AdminProducts.updateCharCount(el);
                });
            }
        }, 100);

    },

    uploadImage: async function(input) {
        if (!input.files || !input.files[0]) return;
        const formData = new FormData();
        formData.append('file', input.files[0]);
        try {
            const res = await fetch('/api/admin/upload', { method: 'POST', body: formData });
            const data = await res.json();
            if(data.success) {
                document.getElementById('c_image_url').value = data.path;
                const img = document.getElementById('c_img_preview');
                img.src = data.path;
                img.style.display = 'block';
                document.getElementById('c_img_placeholder').style.display = 'none';
            }
        } catch(e) { console.error(e); }
    },

    save: async function() {
        const data = {
            id: document.getElementById('c_id').value || null,
            slug: document.getElementById('c_slug').value.trim(),
            parent_slug: document.getElementById('c_parent').value || null,
            title_ru: document.getElementById('c_title_ru').value,
            title_ua: document.getElementById('c_title_ua').value,
            image_url: document.getElementById('c_image_url').value,

            // ДОБАВЛЯЕМ СЮДА:
            seo_title_ru: document.getElementById('c_seo_title_ru').value,
            seo_title_ua: document.getElementById('c_seo_title_ua').value,
            seo_description_ru: document.getElementById('c_seo_desc_ru').value,
            seo_description_ua: document.getElementById('c_seo_desc_ua').value
        };

        try {
            const res = await fetch('/api/admin/category/save', {
                method:'POST',
                headers:{'Content-Type':'application/json'},
                body: JSON.stringify(data)
            });
            const ans = await res.json();
            if(ans.success) {
                document.getElementById('catEditModal').classList.remove('active');
                this.load(); // Перезагружаем список
            } else { alert('Ошибка сохранения'); }
        } catch(e) { console.error(e); }
    },

    delete: async function(id) {
        const isUA = this.lang === 'ua';
        const msg = isUA ? 'Видалити категорію? Товари можуть залишитись без групи.' : 'Удалить категорию? Товары могут остаться без группы.';
        if(!confirm(msg)) return;

        await fetch('/api/admin/category/delete', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({id}) });
        this.load();
    },

    saveOrder: async function(container) {
        // Собираем ID родителей
        const ids = Array.from(container.querySelectorAll('.cat-item-row')).map(el => el.getAttribute('data-id'));
        await fetch('/api/admin/category/reorder', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({ids}) });
    }
};

document.addEventListener('DOMContentLoaded', () => {
    // Определяем страницу и запускаем нужное
    if (document.getElementById('ordersTableBody')) {
        Admin.init();
    }
    if (document.getElementById('productsTableBody')) {
        AdminProducts.init();
    }
    if (document.getElementById('showcaseContainer')) {
        AdminShowcase.init();
    }
    // Для категорий (Только если есть модалка категорий)
    if (document.getElementById('catsModal')) {
        AdminCats.init();
    }
    if (document.getElementById('reviewsContainer')) {
        AdminReviews.init();
    }
    // 2. Инициализация глобальных элементов (Меню есть на ВСЕХ страницах)
    // Ставим это в конец, без проверок if, так как сайдбар есть везде.
    if (typeof AdminSidebar !== 'undefined') {
        AdminSidebar.init();
    }
    if (document.getElementById('s_site_url')) {
        AdminSettings.init();
    }
});

// === УПРАВЛЕНИЕ БАННЕРАМИ (ФОТО + ВИДЕО CROP) ===
const AdminBanners = {
    cropper: null,
    currentFile: null,
    isEditMode: false, // Редактируем старый или грузим новый?
    editId: null,      // ID баннера при редактировании

    init: function() {
        if (!document.getElementById('bannersGrid')) return;
        this.lang = document.documentElement.lang === 'uk' ? 'ua' : 'ru';
        this.load();

        // Слушаем выбор файла
        document.getElementById('bannerFileInput')?.addEventListener('change', (e) => this.handleFileSelect(e.target));

        // ДОБАВЬ ЭТО: Слушаем отправку формы
        document.getElementById('addBannerForm')?.addEventListener('submit', (e) => {
            e.preventDefault();
            this.confirmSave(); // Вызываем сохранение
        });

        document.getElementById('deviceTypeSelect')?.addEventListener('change', () => {
            const img = document.getElementById('cropImage');
            if (this.cropper && img && img.complete && img.naturalWidth) {
                this.cropper.setAspectRatio(NaN);
            }
        });
    },

    confirmSave: function() {
        const deviceType = document.getElementById('deviceTypeSelect').value;
        const targetLang = document.getElementById('targetLangSelect').value; // НОВОЕ

        if (this.isEditMode) {
            this.saveVirtualCrop(deviceType, targetLang);
        } else {
            if (!this.currentFile) return alert("Выберите файл");

            if (this.cropper && this.currentFile.type.startsWith('image/')) {
                this.cropper.getCroppedCanvas().toBlob((blob) => {
                    const ext = this.currentFile.name.split('.').pop();
                    const file = new File([blob], "banner." + ext, { type: this.currentFile.type });
                    this.uploadFile(file, deviceType, targetLang);
                });
            } else {
                this.uploadFile(this.currentFile, deviceType, targetLang);
            }
        }
    },

    saveVirtualCrop: async function(deviceType, targetLang) {
        if (!this.cropper) return;
        const data = this.cropper.getData();
        const imgData = this.cropper.getImageData();

        // Формируем CSS (зум и сдвиг)
        const widthPct = (imgData.naturalWidth / data.width) * 100;
        const heightPct = (imgData.naturalHeight / data.height) * 100;
        const xPct = (data.x / imgData.naturalWidth) * 100;
        const yPct = (data.y / imgData.naturalHeight) * 100;

        const cssStyle = `width:${widthPct.toFixed(2)}%!important;height:${heightPct.toFixed(2)}%!important;transform:translate(-${xPct.toFixed(2)}%,-${yPct.toFixed(2)}%)!important;transform-origin:0 0!important;object-fit:fill!important;max-width:none!important;`;

        try {
            await fetch('/api/admin/banner/update_style', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({ id: this.editId, css_style: cssStyle, device_type: deviceType, target_lang: targetLang })
            });
            this.closeBannerModal();
            this.load(); // Перезагружаем список
        } catch(e) { console.error(e); }
    },

    load: async function() {
        try {
            const res = await fetch('/api/admin/banners');
            const data = await res.json();
            if (data.success) this.render(data.banners);
        } catch(e) { console.error(e); }
    },

    render: function(list) {
        const container = document.getElementById('bannersGrid');
        const isUA = this.lang === 'ua';

        if (list.length === 0) {
            container.innerHTML = `<div style="grid-column:1/-1; text-align:center; padding:40px; color:#94a3b8;">${isUA ? 'Банерів немає.' : 'Баннеров нет.'}</div>`;
            return;
        }

        container.innerHTML = list.map(b => {
            let mediaHtml = '';

            if (b.file_type === 'video') {
                // ИЗМЕНЕНИЯ:
                // 1. Убрал autoplay
                // 2. onmouseenter/leave перенес на DIV-обертку
                // 3. pointer-events: none осталось на видео, чтобы не было кнопок браузера
                mediaHtml = `
                <div style="position:relative; width:100%; height:120px; overflow:hidden; background:#000; cursor: pointer;"
                     onmouseenter="const v = this.querySelector('video'); if (v && v.readyState < 2) v.load(); v?.play()?.catch(() => {});"
                     onmouseleave="const v = this.querySelector('video'); if (v) { v.pause(); v.currentTime = 0; }">

                    <video src="${b.filename}"
                           preload="metadata"
                           style="width:100%; height:100%; object-fit:contain; ${b.css_style || ''}; pointer-events: none;"
                           muted loop playsinline disablepictureinpicture tabindex="-1">
                    </video>

                    <div style="position:absolute; top:0; left:0; width:100%; height:100%; z-index:10;"></div>
                </div>`;
            } else {
                mediaHtml = `<img src="${b.filename}" class="banner-preview">`;
            }

            const visBadge = b.is_visible
                ? `<span class="badge badge-vis">OK</span>`
                : `<span class="badge badge-hid">OFF</span>`;

            const btnEditTitle = isUA ? 'Змінити область' : 'Изменить область';

            return `
            <div class="banner-card" data-id="${b.id}" data-type="${b.file_type}" data-src="${b.filename}">
                ${mediaHtml}
                <div class="banner-footer">
                    <div style="display:flex; align-items:center; gap:8px;">
                        <div class="drag-handle" title="Move">:::</div>
                        ${visBadge}
                    </div>
                    <div class="action-group">
                        <button class="btn-icon" title="${btnEditTitle}" onclick="AdminBanners.editCrop(${b.id}, '${b.filename}', '${b.file_type}', '${b.device_type}', '${b.target_lang}')">✂️</button>
                        <button class="btn-icon" onclick="AdminBanners.toggleVis(${b.id}, ${b.is_visible})">${b.is_visible ? '👁️' : '🙈'}</button>
                        <button class="btn-icon red" onclick="AdminBanners.delete(${b.id})">🗑️</button>
                    </div>
                </div>
            </div>`;
        }).join('');

        new Sortable(container, {
            handle: '.drag-handle',
            animation: 150,
            ghostClass: 'sortable-ghost',
            onEnd: () => this.saveOrder()
        });
    },

    // === 1. ЗАГРУЗКА НОВОГО ФАЙЛА ===
    // 1. Когда выбрали файл - показываем его в Кроппере
    handleFileSelect: function(input) {
        if (!input.files || !input.files[0]) return;
        this.currentFile = input.files[0];

        const wrapper = document.getElementById('cropWrapper');
        const videoWrapper = document.getElementById('videoPreviewWrapper');
        const videoEl = document.getElementById('bannerVideoPreview');
        const image = document.getElementById('cropImage');

        if (this.cropper) {
            this.cropper.destroy();
            this.cropper = null;
        }

        if (this.currentFile.type.startsWith('image/')) {
            if (videoWrapper) videoWrapper.style.display = 'none';
            if (videoEl) { videoEl.pause(); videoEl.removeAttribute('src'); videoEl.load(); }

            const reader = new FileReader();
            reader.onload = (e) => {
                wrapper.style.display = 'block';
                image.onload = () => {
                    image.onload = null;
                    this.initCropper(image);
                };
                image.src = e.target.result;
            };
            reader.readAsDataURL(this.currentFile);
        } else if (this.currentFile.type.startsWith('video/')) {
            wrapper.style.display = 'none';
            if (videoWrapper && videoEl) {
                const url = URL.createObjectURL(this.currentFile);
                videoEl.src = url;
                videoWrapper.style.display = 'block';
            }
        } else {
            wrapper.style.display = 'none';
            if (videoWrapper) videoWrapper.style.display = 'none';
        }
    },

    // === 2. РЕДАКТИРОВАНИЕ СУЩЕСТВУЮЩЕГО ===
    editCrop: function(id, src, type, deviceType, targetLang) {
        this.isEditMode = true;
        this.editId = id;

        const modal = document.getElementById('cropModal');
        modal.style.display = 'flex';

        const selectDevice = document.getElementById('deviceTypeSelect');
        if (selectDevice && deviceType) selectDevice.value = deviceType;

        const selectLang = document.getElementById('targetLangSelect');
        if (selectLang && targetLang) selectLang.value = targetLang;

        document.getElementById('fileInputGroup').style.display = 'none';

        const wrapper = document.getElementById('cropWrapper');
        const videoWrapper = document.getElementById('videoPreviewWrapper');
        const videoEl = document.getElementById('bannerVideoPreview');
        const image = document.getElementById('cropImage');

        if (this.cropper) {
            this.cropper.destroy();
            this.cropper = null;
        }

        if (type === 'video') {
            wrapper.style.display = 'none';
            if (videoWrapper && videoEl) {
                videoEl.pause();
                videoEl.src = src;
                videoEl.load();
                videoWrapper.style.display = 'block';
                videoEl.play().catch(() => {});
            }
            return;
        }

        if (videoWrapper) videoWrapper.style.display = 'none';
        if (videoEl) { videoEl.pause(); videoEl.removeAttribute('src'); videoEl.load(); }

        wrapper.style.display = 'block';
        image.onload = () => {
            image.onload = null;
            this.initCropper(image);
        };
        image.src = src;
    },

    // --- ЛОГИКА ВИДЕО: Получить кадр ---
    openVideoCropper: function(file) {
        const url = URL.createObjectURL(file);
        this.captureFrameFromUrl(url);
    },

    captureFrameFromUrl: function(url) {
        const video = document.createElement('video');
        video.src = url;
        video.muted = true;
        video.crossOrigin = "anonymous"; // важно для существующих файлов
        video.currentTime = 1; // Берем кадр на 1й секунде

        video.onloadeddata = async () => {
             // Ждем чуть-чуть, чтобы кадр точно отрендерился
             video.play(); // Запускаем на миг
             setTimeout(() => {
                 video.pause();
                 const canvas = document.createElement('canvas');
                 canvas.width = video.videoWidth;
                 canvas.height = video.videoHeight;
                 const ctx = canvas.getContext('2d');
                 ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
                 const dataUrl = canvas.toDataURL();
                 this.initCropper(dataUrl, true); // true = isVideo
             }, 300);
        };
        video.load();
    },

    // --- ЗАПУСК КРОППЕРА (ОБЩИЙ) ---
    getAspectRatioByDevice: function() {
        // Свободное выделение без привязки к пропорциям устройства
        return NaN;
    },

    initCropper: function(image) {
        if (typeof Cropper === 'undefined') {
            console.error('Cropper не загрузился (проверь CSP / сеть для cropper.min.js)');
            return;
        }
        if (this.cropper) {
            this.cropper.destroy();
            this.cropper = null;
        }
        const ratio = this.getAspectRatioByDevice();
        requestAnimationFrame(() => {
            if (!image.naturalWidth) return;
            this.cropper = new Cropper(image, {
                viewMode: 1,
                dragMode: 'crop',
                aspectRatio: ratio,
                autoCropArea: 1,
                responsive: true,
                restore: false,
                guides: true,
                center: true,
                highlight: true,
                background: false,
                cropBoxMovable: true,
                cropBoxResizable: true,
                toggleDragModeOnDblclick: false,
                ready: () => {
                    const containerData = this.cropper.getContainerData();
                    const imageData = this.cropper.getImageData();

                    const scale = Math.min(
                        containerData.width / imageData.naturalWidth,
                        containerData.height / imageData.naturalHeight
                    );
                    const canvasWidth = imageData.naturalWidth * scale;
                    const canvasHeight = imageData.naturalHeight * scale;
                    const left = (containerData.width - canvasWidth) / 2;
                    const top = (containerData.height - canvasHeight) / 2;

                    this.cropper.setCanvasData({
                        left,
                        top,
                        width: canvasWidth,
                        height: canvasHeight
                    });

                    // Рамка выделения ровно на всё фото целиком
                    this.cropper.setCropBoxData({
                        left,
                        top,
                        width: canvasWidth,
                        height: canvasHeight
                    });
                }
            });
        });
    },

    // === 3. ПОДТВЕРЖДЕНИЕ ===
    confirmCrop: function() {
        const deviceType = document.getElementById('deviceTypeSelect').value;

        if (this.cropper && this.currentFile.type.startsWith('image/')) {
            // Если это картинка - обрезаем физически
            this.cropper.getCroppedCanvas().toBlob((blob) => {
                const ext = this.currentFile.name.split('.').pop();
                const croppedFile = new File([blob], "banner." + ext, { type: this.currentFile.type });
                this.uploadFile(croppedFile, deviceType);
            });
        } else {
            // Если видео - шлем как есть
            this.uploadFile(this.currentFile, deviceType);
        }
    },

    closeCropModal: function() {
        document.getElementById('cropModal').classList.remove('active');
        if (this.cropper) { this.cropper.destroy(); this.cropper = null; }
    },

    // --- API ЗАПРОСЫ ---
    uploadFile: async function(file, deviceType, targetLang) {
        const formData = new FormData();
        formData.append('file', file);
        formData.append('device_type', deviceType);
        formData.append('target_lang', targetLang);

        try {
            const res = await fetch('/api/admin/banner/upload', { method: 'POST', body: formData });

            if (res.status === 413) {
                alert(this.lang === 'ua' ? 'Файл занадто великий! Максимум 10 МБ.' : 'Файл слишком большой! Максимум 10 МБ.');
                btn.textContent = oldText; btn.disabled = false;
                return;
            }
            if (!res.ok) throw new Error('HTTP error ' + res.status);

            const data = await res.json();
            if (data.success) {
                this.closeBannerModal();
                this.load();
            } else {
                alert("Ошибка: " + data.error);
            }
        } catch(e) { console.error(e); }
    },

    closeBannerModal: function() {
        document.getElementById('cropModal').style.display = 'none';
        if (this.cropper) { this.cropper.destroy(); this.cropper = null; }
    },

    updateStyle: async function(id, cssStyle) {
        try {
            await fetch('/api/admin/banner/update_style', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({id, css_style: cssStyle})
            });
            this.load();
        } catch(e) { console.error(e); }
    },

    delete: async function(id) {
        if(!confirm('Удалить?')) return;
        await fetch('/api/admin/banner/delete', {
            method: 'POST',
            headers: {'Content-Type':'application/json'},
            body: JSON.stringify({id})
        });
        this.load();
    },

    toggleVis: async function(id, cur) {
        await fetch('/api/admin/banner/visibility', {
            method: 'POST',
            headers: {'Content-Type':'application/json'},
            body: JSON.stringify({id, is_visible: !cur})
        });
        this.load();
    },

    saveOrder: async function() {
        const ids = Array.from(document.querySelectorAll('.banner-card')).map(el => el.getAttribute('data-id'));
        await fetch('/api/admin/banner/reorder', {
            method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify({ids})
        });
    }
};

// === АДМИНКА ОТЗЫВОВ ===
const AdminReviews = {
    lang: 'ru', // По умолчанию

    init: function() {
        // Определяем язык по тегу html или URL
        this.lang = document.documentElement.lang === 'uk' || window.location.pathname.includes('/ua/') ? 'ua' : 'ru';

        if (document.getElementById('reviewsContainer')) {
            this.load();
        }
    },

    load: async function() {
        const container = document.getElementById('reviewsContainer');
        const loadingText = this.lang === 'ua' ? 'Завантаження...' : 'Загрузка...';
        container.innerHTML = `<div style="text-align:center; padding:20px;">${loadingText}</div>`;

        try {
            const res = await fetch('/api/admin/reviews');
            const data = await res.json();
            if (data.success) {
                this.render(data.reviews);
            } else {
                container.innerHTML = 'Error';
            }
        } catch (e) {
            console.error(e);
            container.innerHTML = 'Connection Error';
        }
    },

    render: function(list) {
        const container = document.getElementById('reviewsContainer');
        const isUA = this.lang === 'ua';

        if (list.length === 0) {
            container.innerHTML = `<div style="text-align:center;">${isUA ? 'Відгуків поки немає' : 'Отзывов пока нет'}</div>`;
            return;
        }

        const TEXT = {
            replyLabel: isUA ? 'Відповідь адміністратора:' : 'Ответ администратора:',
            placeholder: isUA ? 'Напишіть відповідь...' : 'Напишите ответ...',
            visible: isUA ? '👁️ Видно' : '👁️ Виден',
            hidden: isUA ? '🙈 Приховано' : '🙈 Скрыт',
            delete: isUA ? 'Видалити' : 'Удалить',
            save: isUA ? 'Зберегти' : 'Сохранить',
            confirmDel: isUA ? 'Видалити цей відгук безповоротно?' : 'Удалить этот отзыв безвозвратно?',
            saved: isUA ? 'Збережено!' : 'Сохранено!'
        };

        container.innerHTML = list.map(r => {
            const replyVal = r.reply || '';
            const stars = '★'.repeat(r.rating) + '☆'.repeat(5 - r.rating);

            const isVis = (r.is_visible == 1) ? 1 : 0;
            const isHiddenClass = isVis ? '' : 'hidden-rev';
            const visBtnText = isVis ? TEXT.visible : TEXT.hidden;

            // КРАСИВЫЙ РЕНДЕР КОММЕНТАРИЯ ДЛЯ АДМИНКИ
            let fmtComment = window.escapeHTML(r.comment || "");

            if (fmtComment.includes(' | ')) {
                let parts = fmtComment.split(' | ');
                let rawTags = parts.slice(1).join(' | ');

                let tagsList = rawTags.split(';')
                                      .map(t => t.trim())
                                      .filter(t => t.length > 0)
                                      .map(t => `<span style="background: #f1f5f9; padding: 2px 6px; border-radius: 4px; margin-right: 4px; display: inline-block; margin-bottom: 4px;">🏷️ ${t}</span>`)
                                      .join('');

                fmtComment = `${parts[0]}<div style="margin-top: 8px; font-size: 13px; color: #64748b;"><div style="font-weight: bold; margin-bottom: 4px;">✨ Теги Prom:</div>${tagsList}</div>`;
            }
            else if (fmtComment.includes(';') && (fmtComment.includes('Актуальн') || fmtComment.includes('Быстро') || fmtComment.includes('Швидко') || fmtComment.includes('обслуживание') || fmtComment.includes('обслуговування'))) {
                let tagsList = fmtComment.split(';')
                                      .map(t => t.trim())
                                      .filter(t => t.length > 0)
                                      .map(t => `<span style="background: #f1f5f9; padding: 2px 6px; border-radius: 4px; margin-right: 4px; display: inline-block; margin-bottom: 4px;">🏷️ ${t}</span>`)
                                      .join('');

                fmtComment = `<div style="margin-top: 4px; font-size: 13px; color: #64748b;"><div style="font-weight: bold; margin-bottom: 4px;">✨ Теги Prom:</div>${tagsList}</div>`;
            }

            return `
            <div class="rev-admin-card ${isHiddenClass}" id="arev-${r.id}">
                <div class="ra-head">
                    <div>
                        <span class="ra-author">${window.escapeHTML(r.author)}</span>
                        <span style="color:#f59e0b; margin-left:8px;">${stars}</span>
                    </div>
                    <div class="ra-date">${r.date}</div>
                </div>
                <div class="ra-text">${fmtComment}</div>

                <div class="ra-reply-box">
                    <label class="ra-reply-label">${TEXT.replyLabel}</label>
                    <textarea class="ra-textarea" id="reply-${r.id}" placeholder="${TEXT.placeholder}">${replyVal}</textarea>
                    <div class="ra-actions">
                        <div>
                            <button class="btn-small btn-vis" onclick="AdminReviews.toggleVis(${r.id}, ${isVis})">${visBtnText}</button>
                            <button class="btn-small btn-red" onclick="AdminReviews.delete(${r.id}, '${TEXT.confirmDel}')">${TEXT.delete}</button>
                        </div>
                        <button class="btn-small btn-blue" onclick="AdminReviews.saveReply(${r.id}, '${TEXT.saved}')">${TEXT.save}</button>
                    </div>
                </div>
            </div>
            `;
        }).join('');
    },

    saveReply: async function(id, successMsg) {
        const text = document.getElementById(`reply-${id}`).value;
        try {
            const res = await fetch('/api/admin/review/reply', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ id: id, reply: text })
            });
            const d = await res.json();
            if(d.success) {
                alert(successMsg);
                this.load();
            }
        } catch(e){ alert('Error'); }
    },

    toggleVis: async function(id, curState) {
        const newState = (curState == 1) ? 0 : 1;
        try {
            const res = await fetch('/api/admin/review/visibility', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ id: id, is_visible: newState })
            });
            if (res.ok) {
                this.load();
            } else {
                alert('Server Error');
            }
        } catch(e){ console.error(e); }
    },

    delete: async function(id, confirmMsg) {
        if(!confirm(confirmMsg)) return;
        try {
            await fetch('/api/admin/review/delete', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ id: id })
            });
            document.getElementById(`arev-${id}`).remove();
        } catch(e){ alert('Error'); }
    }, // <-- ВАЖНО: Добавлена запятая!

    importPromReviews: async function(input) {
        if (!input.files || input.files.length === 0) return;

        const formData = new FormData();
        formData.append('file', input.files[0]);

        // Показываем индикатор загрузки
        const container = document.getElementById('reviewsContainer');
        container.innerHTML = '<div style="text-align:center; padding:20px;">Импорт отзывов, подождите...</div>';

        try {
            const res = await fetch('/api/admin/import_prom_reviews', {
                method: 'POST',
                body: formData
            });
            const data = await res.json();

            if (data.success) {
                alert(data.message);
            } else {
                alert('Ошибка импорта: ' + data.error);
            }
        } catch (e) {
            console.error(e);
            alert('Ошибка сети при импорте');
        }

        // Сбрасываем input и перезагружаем список
        input.value = '';
        this.load();
    }
};

// === СИСТЕМА УВЕДОМЛЕНИЙ В МЕНЮ ===
const AdminSidebar = {
    init: function() {
        this.checkReviewsBadge();
    },

    checkReviewsBadge: async function() {
        // Ищем ссылку "Отзывы" в меню (ищем по части ссылки 'reviews')
        const links = document.querySelectorAll('.nav-links a');
        let reviewLink = null;
        links.forEach(a => {
            const href = a.getAttribute('href');
            if (href && href.includes('reviews')) reviewLink = a;
        });

        if (!reviewLink) return;

        try {
            // 1. Узнаем, сколько всего отзывов в базе
            const res = await fetch('/api/admin/reviews/count_all');
            const data = await res.json();

            if (data.success) {
                const serverCount = data.count;

                // 2. Узнаем, сколько мы видели в последний раз
                const localCount = parseInt(localStorage.getItem('admin_reviews_seen_count') || '0');

                // 3. Если мы сейчас НА странице отзывов — обновляем просмотры сразу
                if (window.location.href.includes('/reviews')) {
                    localStorage.setItem('admin_reviews_seen_count', serverCount);
                    return; // Бейдж не нужен, мы уже тут и всё видим
                }

                // 4. Считаем разницу
                const newItems = serverCount - localCount;

                if (newItems > 0) {
                    // Рисуем кружочек
                    const badge = document.createElement('span');
                    badge.style.background = '#ef4444';
                    badge.style.color = 'white';
                    badge.style.fontSize = '11px';
                    badge.style.fontWeight = 'bold';
                    badge.style.padding = '2px 6px';
                    badge.style.borderRadius = '10px';
                    badge.style.marginLeft = '8px';
                    badge.style.verticalAlign = 'middle';
                    badge.textContent = `+${newItems}`;

                    reviewLink.appendChild(badge);
                }
            }
        } catch (e) {
            console.error('Ошибка проверки уведомлений:', e);
        }
    }
};

// === НАСТРОЙКИ И БЭКАПЫ ===
const AdminSettings = {
    phones: [],

    init: function() {
        // Если мы не на странице настроек (нет хотя бы одного поля), ничего не делаем
        if (!document.getElementById('s_site_url') && !document.getElementById('phonesListContainer')) return;
        this.load();
        this.loadBackups();
    },

    openTab: function(tabName) {
        document.querySelectorAll('.tab-content').forEach(el => el.classList.remove('active'));
        document.querySelectorAll('.tab-btn').forEach(el => el.classList.remove('active'));

        const targetTab = document.getElementById(`tab-${tabName}`);
        if (targetTab) targetTab.classList.add('active');

        const btns = document.querySelectorAll('.tab-btn');
        const tabIndices = { 'seo': 0, 'backups': 1, 'crm': 2, 'billing': 3, 'contacts_manage': 4 };
        if (tabIndices[tabName] !== undefined) {
            btns[tabIndices[tabName]]?.classList.add('active');
        }
    },

    load: async function() {
        try {
            const res = await fetch('/api/admin/settings');
            const data = await res.json();
            if (data.success) {
                const s = data.settings;

                // Безопасная загрузка полей
                const mapping = {
                    's_site_url': s.site_url,
                    's_gtm_id': s.gtm_id,
                    's_ga4_id': s.ga4_id,
                    's_google_ver': s.google_verification,
                    's_robots': s.robots_txt,
                    's_crm_key': s.crm_api_key,
                    's_gemini_key': s.gemini_api_key,
                    's_np_key': s.nova_poshta_api_key,
                    's_pb_id': s.privatbank_merchant_id,
                    's_pb_pass': s.privatbank_password,
                    's_iban': s.iban_details,
                    's_edrpou': s.edrpou_details,
                    's_beneficiary': s.beneficiary_details
                };

                for (let id in mapping) {
                    const el = document.getElementById(id);
                    if (el) el.value = mapping[id] || '';
                }

                // Загрузка телефонов
                if (s.site_phones) {
                    try {
                        this.phones = JSON.parse(s.site_phones);
                    } catch(e) { this.phones = []; }
                } else {
                    this.phones = [];
                }
                this.renderPhones();

                if(document.getElementById('s_address_ru')) document.getElementById('s_address_ru').value = s.site_address_ru || '';
                if(document.getElementById('s_address_ua')) document.getElementById('s_address_ua').value = s.site_address_ua || '';
            }
        } catch(e) { console.error("Ошибка загрузки настроек:", e); }
    },

    renderPhones: function() {
        const container = document.getElementById('phonesListContainer');
        if (!container) return;

        container.innerHTML = '';
        this.phones.forEach((p, index) => {
            container.innerHTML += `
                <div class="form-group" style="display:flex; gap:10px; align-items:center; background:#f8fafc; padding:10px; border-radius:8px; margin-bottom:10px;">
                    <input type="text" class="form-input" value="${p.number}" placeholder="Номер (н-р: +380...)" onchange="AdminSettings.updatePhone(${index}, 'number', this.value)">
                    <label style="margin:0; font-size:12px; display:flex; align-items:center; gap:5px; cursor:pointer;">
                        <input type="checkbox" ${p.is_viber ? 'checked' : ''} onchange="AdminSettings.updatePhone(${index}, 'is_viber', this.checked)"> Viber
                    </label>
                    <button type="button" onclick="AdminSettings.removePhone(${index})" style="background:none; border:none; color:#ef4444; cursor:pointer; font-size:18px;">&times;</button>
                </div>
            `;
        });
    },

    addPhoneField: function() {
        this.phones.push({ number: '', is_viber: false });
        this.renderPhones();
    },

    updatePhone: function(index, key, value) {
        if (this.phones[index]) {
            this.phones[index][key] = value;
        }
    },

    removePhone: function(index) {
        this.phones.splice(index, 1);
        this.renderPhones();
    },

    save: async function() {
        // Сбор данных с проверкой на существование элементов
        const getVal = (id) => document.getElementById(id)?.value || '';

        // 1. Собираем только основные настройки
        const data = {
            site_url: getVal('s_site_url'),
            gtm_id: getVal('s_gtm_id'),
            ga4_id: getVal('s_ga4_id'),
            google_verification: getVal('s_google_ver'),
            robots_txt: getVal('s_robots'),
            crm_api_key: getVal('s_crm_key'),
            gemini_api_key: getVal('s_gemini_key'),
            nova_poshta_api_key: getVal('s_np_key'),
            privatbank_merchant_id: getVal('s_pb_id'),
            privatbank_password: getVal('s_pb_pass'),
            iban_details: getVal('s_iban'),
            edrpou_details: getVal('s_edrpou'),
            beneficiary_details: getVal('s_beneficiary'),
            site_address_ru: document.getElementById('s_address_ru')?.value || '',
            site_address_ua: document.getElementById('s_address_ua')?.value || '',
            site_phones: JSON.stringify(this.phones)
        };

        try {
            const res = await fetch('/api/admin/settings', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify(data)
            });
            const ans = await res.json();
            if(ans.success) {
                alert('Настройки сохранены!');
            } else {
                alert('Ошибка сервера: ' + (ans.error || 'Неизвестная ошибка'));
            }
        } catch(e) {
            console.error(e);
            alert('Ошибка сети или сбой скрипта');
        }
    },

    loadBackups: async function() {
        const list = document.getElementById('backupsContainer');
        if(!list) return;

        try {
            const res = await fetch('/api/admin/backups');
            const data = await res.json();

            if(data.success && data.backups.length > 0) {
                list.innerHTML = data.backups.map(file => `
                    <li class="backup-item">
                        <strong>${file}</strong>
                        <button class="btn-restore" onclick="AdminSettings.restore('${file}')">Восстановить</button>
                    </li>
                `).join('');
            } else {
                list.innerHTML = '<li style="padding:10px;">Бэкапов нет</li>';
            }
        } catch(e) { console.error(e); }
    },

    restore: async function(filename) {
        if(!confirm(`ВНИМАНИЕ! \nВсе текущие изменения в базе будут потеряны. Вы уверены?`)) return;

        try {
            const res = await fetch('/api/admin/backup/restore', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({ filename })
            });
            const data = await res.json();
            if(data.success) {
                alert('База восстановлена!');
                location.reload();
            }
        } catch(e) { alert('Ошибка сети'); }
    }
};

// 1. Открываем саму модалку
function openBannerModal() {
    const modal = document.getElementById('cropModal');
    if (modal) {
        modal.style.display = 'flex';

        // Сбрасываем флаги, чтобы скрипт понимал: это НОВЫЙ баннер
        AdminBanners.isEditMode = false;
        AdminBanners.editId = null;
        AdminBanners.currentFile = null;

        // Сбрасываем форму
        document.getElementById('addBannerForm').reset();

        // ВОТ ЭТА СТРОКА: принудительно показываем блок выбора файла
        const fileGroup = document.getElementById('fileInputGroup');
        if (fileGroup) fileGroup.style.display = 'block';

        document.getElementById('cropWrapper').style.display = 'none';

        const videoWrapper = document.getElementById('videoPreviewWrapper');
        const videoEl = document.getElementById('bannerVideoPreview');
        if (videoEl) {
            videoEl.pause();
            videoEl.removeAttribute('src');
            videoEl.load();
        }
        if (videoWrapper) videoWrapper.style.display = 'none';
    }
}

// 2. Закрываем модалку
function closeBannerModal() {
    const modal = document.getElementById('cropModal');
    if (modal) {
        modal.style.display = 'none';

        // Очищаем картинку в кроппере, чтобы она не "мелькала" при следующем открытии
        const image = document.getElementById('cropImage');
        if (image) image.src = '';

        const videoEl = document.getElementById('bannerVideoPreview');
        const videoWrapper = document.getElementById('videoPreviewWrapper');
        if (videoEl) {
            videoEl.pause();
            videoEl.removeAttribute('src');
            videoEl.load();
        }
        if (videoWrapper) videoWrapper.style.display = 'none';

        if (AdminBanners.cropper) {
            AdminBanners.cropper.destroy();
            AdminBanners.cropper = null;
        }
    }
}

// Обработка выбора файла выполняется через AdminBanners.init() -> handleFileSelect

// === УПРАВЛЕНИЕ РУЧНОЙ ВЫГРУЗКОЙ ФИДА ===
const AdminExportFeed = {
    categories: [],
    products: [],
    lang: 'ru', // Текущий язык

    openModal: async function() {
        this.lang = document.documentElement.lang === 'uk' || window.location.pathname.includes('/ua/') ? 'ua' : 'ru';

        const modal = document.getElementById('exportFeedModal');
        modal.classList.add('active');
        const treeContainer = document.getElementById('ef_tree');
        treeContainer.innerHTML = this.lang === 'ua' ? 'Завантаження даних...' : 'Загрузка данных...';

        try {
            const [catRes, prodRes] = await Promise.all([
                fetch('/api/categories'),
                fetch('/api/admin/products?sort_by=def&sort_dir=asc')
            ]);
            const catData = await catRes.json();
            const prodData = await prodRes.json();

            if (catData.success && prodData.success) {
                this.categories = catData.categories;
                this.products = prodData.products.filter(p => p.is_visible && !p.deleted_at);
                this.renderTree(treeContainer);
            }
        } catch(e) {
            treeContainer.innerHTML = `<span style="color:red">${this.lang === 'ua' ? 'Помилка завантаження даних' : 'Ошибка загрузки данных'}</span>`;
        }
    },

    renderTree: function(container) {
        const isUA = this.lang === 'ua';
        const roots = this.categories.filter(c => !c.parent_slug).sort((a,b) => a.position - b.position);

        let html = '<ul style="list-style:none; padding-left:0; margin:0;">';

        html += `
            <li style="margin-bottom: 5px;">
                <label style="font-weight:800; cursor:pointer; font-size:16px;">
                    <input type="checkbox" id="ef_check_all" onchange="AdminExportFeed.toggleAll(this.checked)" style="width:16px; height:16px; vertical-align:middle;"> ${isUA ? 'Вибрати все' : 'Выбрать всё'}
                </label>
            </li>
            <li style="margin-bottom: 15px; border-bottom: 2px solid #cbd5e1; padding-bottom: 10px;">
                <label style="font-weight:800; cursor:pointer; font-size:16px;">
                    <input type="checkbox" id="ef_check_in_stock" onchange="AdminExportFeed.toggleAllInStock(this.checked)" style="width:16px; height:16px; vertical-align:middle;"> ${isUA ? 'Вибрати всі в наявності' : 'Выбрать все в наличии'}
                </label>
            </li>
        `;

        html += roots.map(root => this.buildBranch(root)).join('');

        const orphans = this.products.filter(p => !this.categories.find(c => c.slug === p.category));
        if (orphans.length > 0) {
            const noCatText = isUA ? "Без категорії (Не прив'язані)" : "Без категории (Не привязаны)";
            html += `
            <li style="margin-top: 10px;">
                <label style="font-weight:700; cursor:pointer; color:#ef4444;">
                    <input type="checkbox" class="cat-cb" onchange="AdminExportFeed.toggleChildren(this)"> ${noCatText}
                </label>
                <ul style="list-style:none; padding-left:25px; margin-top:5px; border-left: 1px dashed #cbd5e1;">
                    ${orphans.map(p => {
                        const pTitle = isUA ? (p.title_ua || p.title_ru) : p.title_ru;
                        const stockLabel = p.in_stock ? '' : `<span style="color:#ef4444; font-size:11px;">(${isUA ? 'Немає' : 'Нет'})</span>`;
                        return `
                        <li style="margin-bottom:5px; ${p.in_stock ? '' : 'opacity:0.6;'}">
                            <label style="cursor:pointer; font-weight:normal;">
                                <input type="checkbox" class="prod-cb" value="${p.id}" data-in-stock="${p.in_stock ? 1 : 0}" onchange="AdminExportFeed.checkParents(this)">
                                <span style="color:#64748b;">[${p.sku || '-'}]</span> ${pTitle} ${stockLabel}
                            </label>
                        </li>`;
                    }).join('')}
                </ul>
            </li>`;
        }

        html += '</ul>';
        container.innerHTML = html;
    },

    buildBranch: function(cat) {
        const isUA = this.lang === 'ua';
        const childCats = this.categories.filter(c => c.parent_slug === cat.slug).sort((a,b) => a.position - b.position);
        const catProds = this.products.filter(p => p.category === cat.slug).sort((a,b) => a.position - b.position);

        if (childCats.length === 0 && catProds.length === 0) return '';

        const catTitle = isUA ? (cat.title_ua || cat.title_ru) : cat.title_ru;

        let html = `
        <li style="margin-top:8px;">
            <label style="font-weight:700; cursor:pointer; color:#0f172a;">
                <input type="checkbox" class="cat-cb" onchange="AdminExportFeed.toggleChildren(this)"> ${catTitle}
            </label>
            <ul style="list-style:none; padding-left:25px; margin-top:5px; border-left: 1px dashed #cbd5e1;">
        `;

        childCats.forEach(sub => {
            html += this.buildBranch(sub);
        });

        catProds.forEach(p => {
            const pTitle = isUA ? (p.title_ua || p.title_ru) : p.title_ru;
            const stockLabel = p.in_stock ? '' : `<span style="color:#ef4444; font-size:11px;">(${isUA ? 'Немає' : 'Нет'})</span>`;
            html += `
                <li style="margin-bottom:5px; ${p.in_stock ? '' : 'opacity:0.6;'}">
                    <label style="cursor:pointer; font-weight:normal;">
                        <input type="checkbox" class="prod-cb" value="${p.id}" data-in-stock="${p.in_stock ? 1 : 0}" onchange="AdminExportFeed.checkParents(this)">
                        <span style="color:#64748b; font-size:12px;">[${p.sku || '-'}]</span> ${pTitle} ${stockLabel}
                    </label>
                </li>
            `;
        });

        html += `</ul></li>`;
        return html;
    },

    toggleAll: function(checked) {
        if (checked) {
            const checkInStock = document.getElementById('ef_check_in_stock');
            if (checkInStock) checkInStock.checked = false;
        }
        document.getElementById('ef_tree').querySelectorAll('.cat-cb, .prod-cb').forEach(cb => {
            cb.checked = checked;
        });
    },

    toggleAllInStock: function(checked) {
        if (checked) {
            const checkAll = document.getElementById('ef_check_all');
            if (checkAll) checkAll.checked = false;
        }

        const tree = document.getElementById('ef_tree');

        tree.querySelectorAll('.cat-cb').forEach(cb => {
            cb.checked = false;
        });

        tree.querySelectorAll('.prod-cb').forEach(cb => {
            const inStock = cb.getAttribute('data-in-stock') === '1';
            cb.checked = checked ? inStock : false;
        });
    },

    toggleChildren: function(checkbox) {
        const li = checkbox.closest('li');
        const children = li.querySelectorAll('.cat-cb, .prod-cb');
        children.forEach(cb => cb.checked = checkbox.checked);
        this.checkParents(checkbox);
    },

    checkParents: function(checkbox) {
        if (!checkbox.checked) {
            const checkAll = document.getElementById('ef_check_all');
            if (checkAll) checkAll.checked = false;
            const checkInStock = document.getElementById('ef_check_in_stock');
            if (checkInStock) checkInStock.checked = false;

            let parentUl = checkbox.closest('ul');
            while (parentUl && parentUl.id !== 'ef_tree') {
                const parentLi = parentUl.closest('li');
                if (parentLi) {
                    const parentCb = parentLi.querySelector(':scope > label > input[type="checkbox"]');
                    if (parentCb) parentCb.checked = false;
                }
                parentUl = parentLi ? parentLi.closest('ul') : null;
            }
        }
    },

    download: async function() {
        const isUA = this.lang === 'ua';
        const checkedBoxes = document.querySelectorAll('#ef_tree .prod-cb:checked');
        const ids = Array.from(checkedBoxes).map(cb => parseInt(cb.value));

        if (ids.length === 0) {
            alert(isUA ? 'Виберіть хоча б один товар для експорту.' : 'Выберите хотя бы один товар для экспорта.');
            return;
        }

        const lang = document.getElementById('ef_lang').value;
        const btn = document.getElementById('ef_download_btn');
        const oldText = btn.textContent;
        btn.textContent = isUA ? 'Генерація...' : 'Генерация...';
        btn.disabled = true;

        try {
            const res = await fetch('/api/admin/export_custom_feed', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ lang: lang, product_ids: ids })
            });
            const data = await res.json();

            if (data.success) {
                const blob = new Blob([data.xml], { type: 'application/xml;charset=utf-8' });
                const url = URL.createObjectURL(blob);
                const a = document.createElement('a');
                a.href = url;

                const dateStr = new Date().toISOString().slice(0, 10);
                a.download = `radiobox_feed_${lang}_${dateStr}.xml`;

                document.body.appendChild(a);
                a.click();
                document.body.removeChild(a);
                URL.revokeObjectURL(url);
            } else {
                alert((isUA ? 'Помилка: ' : 'Ошибка: ') + data.error);
            }
        } catch(e) {
            alert(isUA ? 'Помилка мережі' : 'Ошибка сети');
        }

        btn.textContent = oldText;
        btn.disabled = false;
    }
};

// === НАСТРОЙКИ АВТОМАТИЧЕСКОГО ФИДА (Google Merchant) ===
const AdminAutoFeed = {
    openModal: async function() {
        const modal = document.getElementById('autoFeedModal');
        modal.classList.add('active');

        // При открытии окна запрашиваем текущие настройки из БД
        try {
            const res = await fetch('/api/admin/settings');
            const data = await res.json();
            if (data.success) {
                document.getElementById('af_sku_from').value = data.settings.feed_sku_from || '';
                document.getElementById('af_sku_to').value = data.settings.feed_sku_to || '';
                document.getElementById('af_in_stock').checked = (data.settings.feed_in_stock_only === '1');
            }
        } catch(e) {
            console.error('Ошибка загрузки настроек фида:', e);
        }
    },

    save: async function() {
        const btn = document.getElementById('af_save_btn');
        const oldText = btn.textContent;
        const isUA = document.documentElement.lang === 'uk' || window.location.pathname.includes('/ua/');

        btn.textContent = '...';
        btn.disabled = true;

        // Собираем данные
        const data = {
            feed_sku_from: document.getElementById('af_sku_from').value.trim(),
            feed_sku_to: document.getElementById('af_sku_to').value.trim(),
            feed_in_stock_only: document.getElementById('af_in_stock').checked ? '1' : '0'
        };

        try {
            // Отправляем на универсальный роут сохранения настроек
            const res = await fetch('/api/admin/settings', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify(data)
            });
            const ans = await res.json();

            if(ans.success) {
                document.getElementById('autoFeedModal').classList.remove('active');
            } else {
                alert((isUA ? 'Помилка: ' : 'Ошибка: ') + ans.error);
            }
        } catch(e) {
            alert(isUA ? 'Помилка мережі' : 'Ошибка сети');
        }

        btn.textContent = oldText;
        btn.disabled = false;
    }
};

// === УПРАВЛЕНИЕ СОПУТСТВУЮЩИМИ ТОВАРАМИ (Живой поиск и 2 списка) ===
let allStoreProducts = [];   // Все товары магазина для выбора
let selectedRelatedIds = []; // ID выбранных сопутствующих

AdminProducts.loadRelatedProducts = async function(productId) {
    selectedRelatedIds = [];

    try {
        // Параллельно загружаем все товары магазина и уже привязанные сопутствующие
        const [allRes, relRes] = await Promise.all([
            fetch('/api/admin/products?sort_by=def&sort_dir=asc'),
            fetch(`/api/admin/product/${productId}/related`)
        ]);

        const allData = await allRes.json();
        const relData = await relRes.json();

        if (allData.success) {
            // Исключаем из общего списка сам редактируемый товар
            allStoreProducts = allData.products.filter(p => p.id != productId && !p.deleted_at);
        }

        if (relData.success) {
            selectedRelatedIds = relData.related.map(item => item.id);
        }

        this.renderRelatedLists('');
    } catch (e) {
        console.error("Ошибка загрузки сопутствующих товаров:", e);
    }
};

// Функция отрисовки обоих списков с учетом фильтра (живой поиск)
AdminProducts.renderRelatedLists = function(filterQuery = '') {
    const availableContainer = document.getElementById('availableRelatedList');
    const selectedContainer = document.getElementById('selectedRelatedList');
    if (!availableContainer || !selectedContainer) return;

    const query = filterQuery.toLowerCase().trim();
    // Определяем, украинская ли это версия админки
    const isUaAdmin = this.lang === 'ua' || document.documentElement.lang === 'uk';

    // Функция безопасного выбора названия с учетом языка админки
    const getTitle = (p) => {
        if (isUaAdmin) {
            return p.title_ua || p.title_ru || p.title || 'Товар без назви';
        }
        return p.title_ru || p.title || p.title_ua || 'Товар без названия';
    };

    // 1. Формируем список выбранных
    const selectedProducts = allStoreProducts.filter(p => selectedRelatedIds.includes(p.id));
    const filteredSelected = selectedProducts.filter(p => {
        if (!query) return true;
        return (p.title_ru || '').toLowerCase().includes(query) ||
               (p.title_ua || '').toLowerCase().includes(query) ||
               (p.sku || '').toLowerCase().includes(query);
    });

    if (filteredSelected.length === 0) {
        selectedContainer.innerHTML = '<div style="padding:8px; color:#94a3b8; font-size:12px;">Немає обраних</div>';
    } else {
        selectedContainer.innerHTML = filteredSelected.map(p => {
            const pTitle = getTitle(p);
            return `
            <div style="display:flex; justify-content:space-between; align-items:center; padding:4px 8px; border-bottom:1px solid #f1f5f9; font-size:13px;">
                <span style="overflow:hidden; text-overflow:ellipsis; white-space:nowrap; margin-right:5px;" title="${window.escapeHTML(pTitle)}">
                    <b>${p.sku || ''}</b> - ${window.escapeHTML(pTitle)}
                </span>
                <button type="button" onclick="removeRelatedProduct(${p.id})" style="background:none; border:none; color:#ef4444; font-weight:bold; cursor:pointer; font-size:16px; padding:0 4px;" title="Видалити">&times;</button>
            </div>`;
        }).join('');
    }

    // 2. Формируем список доступных (недобавленных)
    const availableProducts = allStoreProducts.filter(p => !selectedRelatedIds.includes(p.id));
    const filteredAvailable = availableProducts.filter(p => {
        if (!query) return true;
        return (p.title_ru || '').toLowerCase().includes(query) ||
               (p.title_ua || '').toLowerCase().includes(query) ||
               (p.sku || '').toLowerCase().includes(query);
    });

    if (filteredAvailable.length === 0) {
        availableContainer.innerHTML = '<div style="padding:8px; color:#94a3b8; font-size:12px;">Нічого не знайдено</div>';
    } else {
        availableContainer.innerHTML = filteredAvailable.map(p => {
            const pTitle = getTitle(p);
            return `
            <div style="display:flex; justify-content:space-between; align-items:center; padding:4px 8px; border-bottom:1px solid #f1f5f9; font-size:13px;">
                <span style="overflow:hidden; text-overflow:ellipsis; white-space:nowrap; margin-right:5px;" title="${window.escapeHTML(pTitle)}">
                    <b>${p.sku || ''}</b> - ${window.escapeHTML(pTitle)}
                </span>
                <button type="button" onclick="addRelatedProduct(${p.id})" style="background:none; border:none; color:#16a34a; font-weight:bold; cursor:pointer; font-size:16px; padding:0 4px;" title="Додати">+</button>
            </div>`;
        }).join('');
    }
};

// Обработчик ввода в поле живого поиска
function filterRelatedLists(val) {
    AdminProducts.renderRelatedLists(val);
}

// Добавление товара в выбранные
function addRelatedProduct(id) {
    if (!selectedRelatedIds.includes(id)) {
        selectedRelatedIds.push(id);
        const searchVal = document.getElementById('relatedSearchInput').value;
        AdminProducts.renderRelatedLists(searchVal);
    }
}

// Удаление товара из выбранных
function removeRelatedProduct(id) {
    selectedRelatedIds = selectedRelatedIds.filter(item_id => item_id !== id);
    const searchVal = document.getElementById('relatedSearchInput').value;
    AdminProducts.renderRelatedLists(searchVal);
}

// Сохранение связей на сервере при сохранении товара
AdminProducts.saveRelatedProducts = async function(productId) {
    try {
        await fetch('/api/admin/product/related/save', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                product_id: productId,
                related_ids: selectedRelatedIds
            })
        });
    } catch (e) {
        console.error("Ошибка сохранения сопутствующих товаров:", e);
    }
};

// Закрытие увеличенного просмотра фото по Esc (не закрывая форму товара)
document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
        const lightbox = document.getElementById('photoLightboxModal');
        if (lightbox && lightbox.style.display !== 'none') {
            e.preventDefault();
            e.stopPropagation();
            if (typeof AdminProducts !== 'undefined' && AdminProducts.closePhotoPreview) {
                AdminProducts.closePhotoPreview();
            }
        }
    }
}, true);

// ==========================================
// === УПРАВЛЕНИЕ ЧАТАМИ В АДМИНКЕ ===
// ==========================================
const AdminChats = {
    lang: 'ru',
    filter: 'open',
    activeTicketId: null,
    lastKnownUnread: null,
    pollTimer: null,
    baseTitle: null,
    baseFaviconHref: null,
    soundEnabled: true,
    soundUpdating: false,
    soundUpdatedAt: 0,
    audioCtx: null,

    applySoundButtonUI() {
        const btn = document.getElementById('chatSoundToggleBtn');
        if (!btn) return;
        const enabled = Boolean(this.soundEnabled);
        btn.setAttribute('aria-pressed', String(enabled));
        btn.classList.toggle('active', enabled);
        btn.classList.toggle('is-muted', !enabled);
        const onLabel = btn.dataset.labelOn || '🔊 Звук';
        const offLabel = btn.dataset.labelOff || '🔇 Без звука';
        btn.textContent = enabled ? onLabel : offLabel;
    },

    showToast: function(message, type = 'info') {
        let container = document.getElementById('chatToastContainer');
        if (!container) {
            container = document.createElement('div');
            container.id = 'chatToastContainer';
            container.style.cssText = 'position:fixed;right:20px;bottom:20px;z-index:9999;display:flex;flex-direction:column;gap:8px;pointer-events:none;';
            document.body.appendChild(container);
        }

        const toast = document.createElement('div');
        const isError = type === 'error';
        toast.style.cssText = [
            'pointer-events:auto',
            'min-width:240px',
            'max-width:380px',
            'padding:10px 14px',
            'border-radius:8px',
            'color:#fff',
            'font-size:13px',
            'font-weight:600',
            'box-shadow:0 6px 18px rgba(15,23,42,0.22)',
            `background:${isError ? '#dc2626' : '#0f172a'}`,
            'transition:opacity 0.25s ease'
        ].join(';');
        toast.textContent = String(message || '');
        container.appendChild(toast);

        setTimeout(() => {
            toast.style.opacity = '0';
            setTimeout(() => toast.remove(), 250);
        }, 3500);
    },

    unlockAudioContext: function() {
        try {
            const AudioCtx = window.AudioContext || window.webkitAudioContext;
            if (!AudioCtx) return null;
            if (!this.audioCtx) {
                this.audioCtx = new AudioCtx();
            }
            if (this.audioCtx.state === 'suspended') {
                this.audioCtx.resume().catch(() => {});
            }
            return this.audioCtx;
        } catch (e) {
            return null;
        }
    },

    async setSoundEnabled(enabled, persist = true) {
        const prev = this.soundEnabled;
        const next = Boolean(enabled);
        this.soundEnabled = next;
        this.soundUpdating = true;
        this.soundUpdatedAt = Date.now();
        this.applySoundButtonUI();

        if (next) {
            this.unlockAudioContext();
        }

        if (!persist) {
            this.soundUpdating = false;
            return;
        }

        try {
            const resp = await fetch('/api/admin/chats/sound', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ enabled: next }),
            });
            const data = await resp.json();
            if (!resp.ok || !data.success) {
                throw new Error(data.error || 'Failed to save sound setting');
            }
            this.soundEnabled = Boolean(data.sound_enabled);
            this.soundUpdatedAt = Date.now();
            this.applySoundButtonUI();
        } catch (err) {
            this.soundEnabled = prev;
            this.applySoundButtonUI();
            if (typeof this.showToast === 'function') {
                this.showToast(err.message || 'Ошибка сохранения настройки звука', 'error');
            }
        } finally {
            this.soundUpdating = false;
        }
    },

    playNotificationSound: function() {
        if (!this.soundEnabled) return;
        try {
            const ctx = this.unlockAudioContext();
            if (!ctx) return;

            const triggerBeep = () => {
                const osc = ctx.createOscillator();
                const gain = ctx.createGain();
                osc.type = 'sine';
                osc.frequency.setValueAtTime(880, ctx.currentTime);
                osc.frequency.exponentialRampToValueAtTime(1174.66, ctx.currentTime + 0.12);
                gain.gain.setValueAtTime(0.15, ctx.currentTime);
                gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.35);
                osc.connect(gain);
                gain.connect(ctx.destination);
                osc.start();
                osc.stop(ctx.currentTime + 0.35);
            };

            if (ctx.state === 'suspended') {
                ctx.resume().then(triggerBeep).catch(() => {});
                return;
            }
            triggerBeep();
        } catch (e) {}
    },

    escapeHtml: function(str) {
        return String(str || '')
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;');
    },

    init: function(lang) {
        this.lang = lang || 'ru';
        this.loadTickets();
    },

    setFilter: function(status) {
        this.filter = status;
        document.querySelectorAll('.filter-btn').forEach(b => b.classList.remove('active'));
        const map = { open: 'filterOpen', closed: 'filterClosed', all: 'filterAll' };
        document.getElementById(map[status])?.classList.add('active');
        this.loadTickets();
    },

    initTabIndicator: function() {
        if (this.baseTitle === null) {
            this.baseTitle = document.title.replace(/^\(\d+\+?\)\s*/, '');
        }
        if (this.baseFaviconHref === null) {
            const existingLink = document.querySelector('link[rel~="icon"]:not([data-chat-badge="1"])')
                || document.querySelector('link[rel~="icon"]');
            this.baseFaviconHref = existingLink ? existingLink.href : '';
        }
    },

    setTabBadge: function(count) {
        this.initTabIndicator();

        const numericCount = Number(count) || 0;
        document.title = numericCount > 0 ? `(${numericCount}) ${this.baseTitle}` : this.baseTitle;

        let link = document.querySelector('link[rel="icon"][data-chat-badge="1"]');
        if (!link) {
            link = document.querySelector('link[rel~="icon"]') || document.createElement('link');
            link.rel = 'icon';
            link.setAttribute('data-chat-badge', '1');
            document.head.appendChild(link);
        }

        if (numericCount <= 0) {
            document.querySelectorAll('link[rel~="icon"]').forEach(el => el.remove());

            const cleanLink = document.createElement('link');
            cleanLink.rel = 'icon';

            if (this.baseFaviconHref) {
                if (this.baseFaviconHref.startsWith('data:')) {
                    cleanLink.href = this.baseFaviconHref;
                } else {
                    const sep = this.baseFaviconHref.includes('?') ? '&' : '?';
                    cleanLink.href = `${this.baseFaviconHref}${sep}_cb=${Date.now()}`;
                }
            } else {
                // 1x1 прозрачный GIF, чтобы Chrome гарантированно сбросил canvas-иконку
                cleanLink.href = 'data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7';
            }

            document.head.appendChild(cleanLink);
            return;
        }

        const size = 32;
        const canvas = document.createElement('canvas');
        canvas.width = size;
        canvas.height = size;
        const ctx = canvas.getContext('2d');
        if (!ctx) return;

        const drawBadge = (bgImg) => {
            ctx.clearRect(0, 0, size, size);
            if (bgImg) {
                ctx.drawImage(bgImg, 0, 0, size, size);
            } else {
                // Фолбэк-фон, если у страницы админки нет своего favicon
                ctx.fillStyle = '#0d2b4e';
                ctx.beginPath();
                ctx.arc(size / 2, size / 2, size / 2, 0, Math.PI * 2);
                ctx.fill();
            }

            const text = count > 99 ? '99+' : String(count);
            const radius = text.length > 2 ? 12 : 11;
            const cx = size - radius;
            const cy = radius;

            // Красный кружочек с тонкой светлой обводкой
            ctx.fillStyle = '#ef4444';
            ctx.beginPath();
            ctx.arc(cx, cy, radius, 0, Math.PI * 2);
            ctx.fill();

            ctx.lineWidth = 2;
            ctx.strokeStyle = '#ffffff';
            ctx.stroke();

            // Цифра внутри кружочка
            ctx.fillStyle = '#ffffff';
            ctx.font = `bold ${text.length > 2 ? 10 : 12}px system-ui, -apple-system, sans-serif`;
            ctx.textAlign = 'center';
            ctx.textBaseline = 'middle';
            ctx.fillText(text, cx, cy + 0.5);

            link.href = canvas.toDataURL('image/png');
        };

        if (this.baseFaviconHref && !this.baseFaviconHref.startsWith('data:image/svg+xml')) {
            const img = new Image();
            img.crossOrigin = 'anonymous';
            img.onload = () => drawBadge(img);
            img.onerror = () => drawBadge(null);
            img.src = this.baseFaviconHref;
        } else {
            drawBadge(null);
        }
    },

    updateBadge: function(totalUnread) {
        const badge = document.getElementById('sidebarChatBadge');
        if (badge) {
            if (totalUnread > 0) {
                badge.textContent = totalUnread;
                badge.style.display = 'inline-block';
            } else {
                badge.style.display = 'none';
            }
        }

        this.setTabBadge(totalUnread);

        if (this.lastKnownUnread !== null && totalUnread > this.lastKnownUnread) {
            this.playNotificationSound();
        }
        this.lastKnownUnread = totalUnread;
    },

    loadTickets: async function() {
        try {
            const res = await fetch(`/api/admin/chats?status=${this.filter}`);
            const data = await res.json();
            if (!data.success) return;

            const canSyncSound = !this.soundUpdating && (Date.now() - this.soundUpdatedAt > 1500);
            if (canSyncSound && typeof data.sound_enabled === 'boolean') {
                this.soundEnabled = data.sound_enabled;
                this.applySoundButtonUI();
            }

            this.updateBadge(data.total_unread || 0);

            const container = document.getElementById('ticketsList');
            if (!container) return;

            const isUA = this.lang === 'ua';
            if (!data.tickets.length) {
                container.innerHTML = `<div style="padding:24px; text-align:center; color:#94a3b8; font-size:14px;">${isUA ? 'Діалогів немає' : 'Диалогов нет'}</div>`;
                return;
            }

            container.innerHTML = data.tickets.map(t => {
                const isActive = t.id === this.activeTicketId;
                const badge = t.unread_admin > 0 ? `<span class="ticket-badge">${t.unread_admin}</span>` : '';
                const clientLabel = t.user_name ? this.escapeHtml(t.user_name) : (isUA ? `Гість #${t.id}` : `Гость #${t.id}`);
                const aiTag = t.ai_paused ? (isUA ? '👤 Менеджер' : '👤 Менеджер') : '🤖 AI';
                return `
                    <div class="ticket-item ${isActive ? 'active' : ''}" onclick="AdminChats.openTicket(${t.id})">
                        <div class="ticket-top">
                            <span class="ticket-title">${this.escapeHtml(t.subject)}</span>
                            ${badge}
                        </div>
                        <div class="ticket-preview">${this.escapeHtml(t.last_message || '')}</div>
                        <div class="ticket-meta">
                            <span>${clientLabel} • ${aiTag}</span>
                            <span>${(t.updated_at || '').slice(5, 16)}</span>
                        </div>
                    </div>
                `;
            }).join('');
        } catch (e) {
            console.error('Ошибка загрузки чатов:', e);
        }
    },

    openTicket: async function(ticketId) {
        this.activeTicketId = ticketId;
        await this.loadMessages(ticketId, true);
        this.loadTickets();
    },

    loadMessages: async function(ticketId, scrollBottom = false) {
        try {
            const res = await fetch(`/api/admin/chats/${ticketId}/messages`);
            const data = await res.json();
            if (!data.success) return;

            const pane = document.getElementById('dialogPane');
            if (!pane) return;

            const t = data.ticket;
            const isUA = this.lang === 'ua';
            const clientName = t.user_name ? this.escapeHtml(t.user_name) : (isUA ? `Гість #${t.id}` : `Гость #${t.id}`);

            const aiBtnText = t.ai_paused
                ? (isUA ? '🤖 Увімкнути ШІ' : '🤖 Включить ИИ')
                : (isUA ? '⏸ Пауза ШІ' : '⏸ Пауза ИИ');
            const aiBtnClass = t.ai_paused ? 'ai-off' : 'ai-on';

            const statusBtnText = t.status === 'open'
                ? (isUA ? '✓ Закрити чат' : '✓ Закрыть чат')
                : (isUA ? '↺ Відкрити знову' : '↺ Открыть снова');

            const msgsHtml = data.messages.map(m => {
                let cls = 'msg-user';
                let senderLabel = clientName;
                if (m.sender === 'ai') {
                    cls = 'msg-ai';
                    senderLabel = '🤖 Gemini AI';
                } else if (m.sender === 'admin') {
                    cls = 'msg-admin';
                    senderLabel = isUA ? 'Менеджер' : 'Менеджер';
                }
                return `
                    <div class="msg-bubble ${cls}">
                        <div>${this.escapeHtml(m.text)}</div>
                        <span class="msg-meta">${senderLabel} • ${(m.created_at || '').slice(11, 16)}</span>
                    </div>
                `;
            }).join('');

            const existingInput = document.getElementById('adminReplyInput');
            const draftText = (existingInput && existingInput.dataset.ticketId == ticketId) ? existingInput.value : '';

            pane.innerHTML = `
                <div class="dialog-header">
                    <div class="dialog-info">
                        <h3>${this.escapeHtml(t.subject)}</h3>
                        <span>${clientName} • ID #${t.id} • ${t.lang.toUpperCase()}</span>
                    </div>
                    <div class="dialog-actions">
                        <button class="btn-sm ${aiBtnClass}" onclick="AdminChats.toggleAI(${t.id}, ${t.ai_paused ? 0 : 1})">${aiBtnText}</button>
                        <button class="btn-sm danger" onclick="AdminChats.toggleStatus(${t.id}, '${t.status === 'open' ? 'closed' : 'open'}')">${statusBtnText}</button>
                    </div>
                </div>
                <div class="messages-area" id="adminMessagesArea">
                    ${msgsHtml || `<div class="empty-state">${isUA ? 'Повідомлень ще немає' : 'Сообщений пока нет'}</div>`}
                </div>
                <div class="reply-box">
                    <textarea id="adminReplyInput" data-ticket-id="${t.id}" placeholder="${isUA ? 'Напишіть відповідь клієнту (Enter — відправити)...' : 'Напишите ответ клиенту (Enter — отправить)...'}" onkeydown="if(event.key==='Enter' && !event.shiftKey){event.preventDefault(); AdminChats.sendReply(${t.id});}">${this.escapeHtml(draftText)}</textarea>
                    <button class="btn-send" onclick="AdminChats.sendReply(${t.id})">${isUA ? 'Надіслати' : 'Отправить'}</button>
                </div>
            `;

            const area = document.getElementById('adminMessagesArea');
            if (area && scrollBottom) {
                area.scrollTop = area.scrollHeight;
            }
        } catch (e) {
            console.error('Ошибка загрузки сообщений:', e);
        }
    },

    sendReply: async function(ticketId) {
        const input = document.getElementById('adminReplyInput');
        if (!input) return;
        const text = input.value.trim();
        if (!text) return;

        input.value = '';
        try {
            const res = await fetch(`/api/admin/chats/${ticketId}/reply`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ message: text })
            });
            const data = await res.json();
            if (data.success) {
                await this.loadMessages(ticketId, true);
                this.loadTickets();
            }
        } catch (e) {
            console.error('Ошибка отправки ответа:', e);
        }
    },

    toggleAI: async function(ticketId, pauseVal) {
        try {
            await fetch(`/api/admin/chats/${ticketId}/toggle_ai`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ ai_paused: pauseVal })
            });
            await this.loadMessages(ticketId, false);
            this.loadTickets();
        } catch (e) {}
    },

    toggleStatus: async function(ticketId, newStatus) {
        try {
            await fetch(`/api/admin/chats/${ticketId}/status`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ status: newStatus })
            });
            await this.loadMessages(ticketId, false);
            this.loadTickets();
        } catch (e) {}
    }
};

// Фоновый опрос непрочитанных сообщений на любой странице админки (раз в 5 секунд)
document.addEventListener('DOMContentLoaded', () => {
    const isAdminPage = window.location.pathname.startsWith('/admin/') && !window.location.pathname.includes('/login');
    if (!isAdminPage) return;

    AdminChats.initTabIndicator();
    AdminChats.applySoundButtonUI();

    const soundBtn = document.getElementById('chatSoundToggleBtn');
    if (soundBtn) {
        soundBtn.addEventListener('click', () => {
            AdminChats.setSoundEnabled(!AdminChats.soundEnabled, true);
        });
    }

    const pollAdminChats = async () => {
        if (document.getElementById('ticketsList')) {
            await AdminChats.loadTickets();
            if (AdminChats.activeTicketId) {
                const area = document.getElementById('adminMessagesArea');
                const wasNearBottom = area ? (area.scrollHeight - area.scrollTop - area.clientHeight < 60) : true;
                await AdminChats.loadMessages(AdminChats.activeTicketId, wasNearBottom);
            }
        } else {
            try {
                const res = await fetch('/api/admin/chats?status=open');
                const data = await res.json();
                if (data.success) {
                    const canSyncSound = !AdminChats.soundUpdating && (Date.now() - AdminChats.soundUpdatedAt > 1500);
                    if (canSyncSound && typeof data.sound_enabled === 'boolean') {
                        AdminChats.soundEnabled = data.sound_enabled;
                        AdminChats.applySoundButtonUI();
                    }
                    AdminChats.updateBadge(data.total_unread || 0);
                }
            } catch (e) {}
        }
    };

    pollAdminChats();
    AdminChats.pollTimer = setInterval(pollAdminChats, 5000);
});