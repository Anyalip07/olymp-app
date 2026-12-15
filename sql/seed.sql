INSERT INTO tournaments (name, date, status) VALUES
('Осенний кубок по программированию', '2026-11-20', 'finished'),
('Зимний командный турнир', '2026-12-18', 'running');

INSERT INTO teams (name, organization, created_at) VALUES
('Байт-шторм', 'ЛГТУ', '2026-11-01'),
('Алгоритм+', 'Лицей №1', '2026-11-03'),
('Код и кофе', 'ЛГТУ', '2026-11-05');

INSERT INTO participants (team_id, full_name, role) VALUES
(1, 'Иванов Алексей Сергеевич', 'captain'),
(1, 'Смирнова Дарья Олеговна', 'member'),
(2, 'Кузнецов Егор Дмитриевич', 'captain'),
(3, 'Попова Анна Викторовна', 'captain');

INSERT INTO tasks (tournament_id, title, max_score) VALUES
(1, 'Сумма элементов с условием', 100),
(1, 'Кратчайший путь в сетке', 150),
(2, 'Расписание аудиторий', 100),
(2, 'Балансировка нагрузки', 200);

INSERT INTO submissions (team_id, task_id, verdict, score) VALUES
(1, 1, 'OK', 100),
(1, 2, 'OK', 150),
(2, 1, 'OK', 100),
(2, 2, 'WA', 40),
(3, 3, 'OK', 100),
(3, 4, 'TLE', 0);
