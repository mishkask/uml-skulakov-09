workspace "ИС грантовой экспертизы" "Вариант 9" {

    !identifiers flat

    model {
        applicant = person "Заявитель" "Подаёт заявку и получает результаты"
        expert = person "Эксперт" "Рецензирует заявки вслепую"
        coordinator = person "Координатор конкурса" "Объявляет конкурс и назначает экспертов"
        council = person "Экспертный совет" "Принимает решение фонда"

        registry = softwareSystem "Реестр публикаций" "Сведения о публикациях и соавторах" "Внешняя"
        mail = softwareSystem "Почтовый сервис" "Доставка писем" "Внешняя"

        grants = softwareSystem "ИС грантовой экспертизы" "Заявки, назначения, рецензии, решения фонда" {
            web = container "Веб-клиент" "Личные кабинеты всех ролей" "TypeScript, React"
            api = container "Backend API" "Правила экспертизы, права доступа, REST" "Java 21, Spring Boot" {
                access = component "Контроль доступа" "Роли и сокрытие имён" "Spring Security"
                grantsCore = component "Конкурсы и заявки" "Конкурс, КритерийОценки, Заявка" "Java"
                participants = component "Участники" "Персона, Организация, Эксперт" "Java"
                assignments = component "Организация экспертизы" "Экспертиза, Назначение" "Java"
                conflicts = component "Проверка конфликтов" "ПравилоКонфликта, КонфликтИнтересов" "Java"
                reviews = component "Рецензирование" "Рецензия, ОценкаПоКритерию" "Java"
                decisions = component "Решения фонда" "РешениеФонда" "Java"
                registryClient = component "Адаптер реестра" "Таймаут и «не проверено»" "Java HTTP Client"
                outbox = component "Исходящие сообщения" "Письмо сохраняется вместе с изменением" "Spring Data JPA"
            }
            db = container "Основная БД" "Данные экспертизы и исходящие сообщения" "PostgreSQL 16" "Database"
            files = container "Файловое хранилище" "Тексты заявок и обезличенные версии" "MinIO, S3 API" "Database"
            queue = container "Очередь сообщений" "Письма на отправку" "RabbitMQ" "Queue"
            worker = container "Фоновый обработчик" "Отправка писем и контроль сроков" "Java 21, Spring Boot"
        }

        applicant -> web "Подаёт заявку, читает результаты" "HTTPS"
        expert -> web "Рецензирует" "HTTPS"
        coordinator -> web "Ведёт конкурс" "HTTPS"
        council -> web "Вносит решения" "HTTPS"
        web -> access "Все запросы" "JSON/HTTPS"

        access -> grantsCore "Пропускает"
        access -> participants "Пропускает"
        access -> assignments "Пропускает"
        access -> reviews "Пропускает"
        access -> decisions "Пропускает"
        assignments -> conflicts "Проверяет кандидатов и членов совета"
        assignments -> participants "Читает экспертов"
        conflicts -> participants "Читает аффилиации"
        grantsCore -> participants "Читает участников заявки"
        decisions -> grantsCore "Заявка и остаток бюджета"
        reviews -> conflicts "Регистрирует самоотвод"
        conflicts -> registryClient "Запрашивает соавторство"
        registryClient -> registry "Совместные публикации" "HTTPS"
        assignments -> outbox "Приглашения"
        decisions -> outbox "Уведомления"
        grantsCore -> files "Тексты заявок" "S3/HTTPS"
        grantsCore -> db "Конкурсы и заявки" "JDBC"
        participants -> db "Участники" "JDBC"
        assignments -> db "Назначения" "JDBC"
        conflicts -> db "Конфликты" "JDBC"
        reviews -> db "Рецензии" "JDBC"
        decisions -> db "Решения" "JDBC"
        outbox -> db "Исходящие" "JDBC"

        worker -> db "Читает исходящие, проверяет сроки" "JDBC/TLS"
        worker -> queue "Публикует и получает письма" "AMQP"
        worker -> mail "Передаёт письма" "SMTP/TLS"
        mail -> expert "Доставляет приглашения" "эл. почта"
        mail -> applicant "Доставляет решения" "эл. почта"
    }

    views {
        systemContext grants "Context" {
            include *
            autolayout lr
        }
        container grants "Containers" {
            include *
            autolayout lr
        }
        component api "Components" {
            include *
            autolayout lr
        }
        styles {
            element "Database" {
                shape cylinder
            }
            element "Queue" {
                shape pipe
            }
            element "Внешняя" {
                background #999999
            }
        }
    }
}
