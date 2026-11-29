#!/usr/bin/env python3
# ruff: noqa: I001 - Import block is un-sorted or un-formatted help: Organize imports (Ruff I001)
# updated by ...: Loreto Notarantonio

# ruff: noqa E402 - Module level import not at top of file
#
from __future__ import annotations

import sys
from timeit import timeit; sys.dont_write_bytecode = True  # type: ignore[assignment]

import os
import re
import yaml
from pathlib import Path
from datetime import datetime
from string import Template



def yaml_include_constructor(loader, node):
    filename = loader.construct_scalar(node)

    return loader.engine.load( filename, _parent=loader.current_file, _stack=loader.include_stack, )


def yaml_constructor_dict_merge(loader, node):
    """# sample
        merge:
            !dict_merge
                - "${ITALIAN_SONGS}/DJ_Francesco/Loreto_selection_list.yaml"
                - "${ITALIAN_SONGS}/Domenico_Modugno/Loreto_selection_list.yaml"

    """
    filenames = loader.construct_sequence(node, deep=True)
    result = {}
    for filename in filenames:
        data = loader.engine.load( filename, _parent=loader.current_file, _stack=loader.include_stack, )
        if not isinstance(data, dict):
            raise TypeError( f"!dict_merge requires a dictionary: {filename}" )
        result.update(data)

    return result


def yaml_constructor_list_merge(loader, node):
    filenames = loader.construct_sequence(node, deep=True)
    result = []

    for filename in filenames:
        data = loader.engine.load( filename, _parent=loader.current_file, _stack=loader.include_stack, )
        if isinstance(data, list):
            result.extend(data)
        elif data is not None:
            result.append(data)

    return result


def join_path(loader, node):
    """# sample
        path: !join_path
            - /home/loreto
            - Music
            - Guccini
            - Rimmel.mp3
    """
    items = loader.construct_sequence(node, deep=True)
    return os.path.join(*(str(item) for item in items))


def join_str(loader, node):
    """ # sample
        filename: !join_str
            - Francesco_
            - Guccini
            - .yaml
    """
    items = loader.construct_sequence(node, deep=True)
    return "".join(str(item) for item in items)



#################################
# --- Loader Personalizzato ---
#################################
class lnYamlLoader(yaml.SafeLoader):
    """Loader YAML con riferimento all'engine e al file corrente."""

    def __init__(
        self,
        stream,
        *,
        engine: "YamlEngine",
        current_file: Path,
        include_stack: tuple[Path, ...],
    ):
        super().__init__(stream)
        self.engine = engine
        self.current_file = current_file
        self.include_stack = include_stack





# --------------------------------
# Registrazione dei tag
# --------------------------------
lnYamlLoader.add_constructor('!include', yaml_include_constructor)
lnYamlLoader.add_constructor('!dict_merge', yaml_constructor_dict_merge )
lnYamlLoader.add_constructor('!list_merge', yaml_constructor_list_merge )
lnYamlLoader.add_constructor('!join_path', join_path)
lnYamlLoader.add_constructor('!join_str', join_str)


#################################
# --- YamlEngine Class ---
#################################
class YamlEngine:

    def __init__( self, logger, search_path: list[str] | None = None, ):
        self.logger = logger

        self.search_path = self._unique_paths( search_path or [] )

        self.include_keypath_separator = "#"
        self.project_env_vars: dict[str, str] = {}
        self.main_config_file: Path | None = None
        self._bootstrapped = False
        self.data: object = {}


    @property
    def bootstrapped(self) -> bool:
        return self._bootstrapped

    def set_bootstrapped(self, value: bool):
        self._bootstrapped = value

    # --------------------------------------------------
    # Utility
    # --------------------------------------------------
    def _unique_paths(self, paths: list[str] | list[Path]) -> list[Path]:
        """Normalizza i percorsi ed elimina i duplicati mantenendo l'ordine."""
        result = []
        for item in paths:
            path = Path(item).expanduser().resolve()
            if path not in result:
                result.append(path)

        return result


    # =================================================
    def _find_variables(self, value: str):
        """ Usa regex per cercare una variabile ${varname} in una stringa
        return: [
                    (start, stop, var_name),
                    (start, stop, var_name),
                ]
        """
        pattern = r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}"

        return [
            (match.start(), match.end(), match.group(1))
            for match in re.finditer(pattern, value)
        ]











    # ====================================================
    def _expand_vars_00(self, value: str) -> str:
        """Espande le variabili di sistema e quelle del progetto.
            1. os.path.expandvars() risolve le variabili d'ambiente del sistema operativo, come ${HOME}.
            2. Template().safe_substitute() risolve le variabili definite nel nostro project_env_vars.
        """
        value = os.path.expanduser(value)
        value = os.path.expandvars(value)
        return Template(value).safe_substitute( self.project_env_vars )


    # ====================================================
    def _expand_vars(self, value: str, from_last: bool = True, step_by_step: bool=False) -> str:
        """
        Espande le variabili definite in project_vars.
            1. os.path.expandvars() risolve le variabili d'ambiente del sistema operativo, come ${HOME}.
            2. Template().safe_substitute() risolve le variabili definite nel nostro project_env_vars.
            2a. oppure utilizza l'output del regex e sostituisce manualmente le variabili

        from_last=True: sostituisce da destra verso sinistra.
        from_last=False: sostituisce da sinistra verso destra.
        """
        value = os.path.expanduser(value)
        value = os.path.expandvars(value)
        variables = self._find_variables(value)

        if variables:
            if not step_by_step:
                value = Template(value).safe_substitute( self.project_env_vars )

            else:
                """ utilizza l'output del regex e sostituisce manualmente le variabili"""
                if from_last:
                    variables.reverse()

                for start, end, var_name in variables:
                    self.logger.info( f"Resolving variable: {var_name}" )

                    if var_name not in self.project_env_vars:
                        self.logger.debug(f"Variable not yet available: {var_name}" )
                        continue

                    replacement = self.project_env_vars[var_name]

                    value = value[:start] + replacement + value[end:]

                    self.logger.notify( f"Variable resolved: {var_name} -> {replacement}" )

        return value


    # ====================================================
    def _expand_path(self, value: str) -> Path:
        value = self._expand_vars(value)
        return Path(value).expanduser()



    # --------------------------------------------------
    # Risoluzione file
    # --------------------------------------------------
    def _resolve_file( self, filename: str, parent: Path | None = None, ) -> Path:
        path = Path(self._expand_vars(filename))
        # path = Path(filename).expanduser()

        candidates = []

        if path.is_absolute():
            candidates.append(path)
        else:
            if parent is not None:
                candidates.append(parent / path)

            candidates.extend(base / path for base in self.search_path)

        for candidate in candidates:
            candidate = candidate.resolve()
            if candidate.is_file():
                return candidate

        raise FileNotFoundError( f"YAML file not found: {filename}" )







    def _load_project_vars(self, main_vars: dict) -> None:
        """
        Carica e risolve le variabili del progetto.

        - Espande le variabili di sistema.
        - Risolve le dipendenze tra project_vars, senza vincoli di ordine.
        - Segnala variabili mancanti.
        - Rileva dipendenze circolari.
        - Aggiorna self.project_vars solo se tutte le variabili sono valide.
        """
        # ------------------------------------------
        # - lettura del nodo project_env_vars
        # - nel file di configurazione
        # ------------------------------------------
        project_env_vars = main_vars.get("project_env_vars", {})
        if not isinstance(project_env_vars, dict):
            raise TypeError(f"project_env_vars must be a mapping" )

        # self.project_env_vars = {}
        pending_vars = {} # conterrà tutte le variabili non risolte al primo passaggio, da risolvere in un secondo passaggio

        # ----------------------------------------------------------
        # - inserimento delle variabili in self.project_env_vars
        # - quelle non risolte vanno in pending_vars
        # ----------------------------------------------------------
        for name, value in project_env_vars.items():
            if not isinstance(name, str) or not isinstance(value, str):
                raise TypeError("project_env_vars keys and values must be strings" )

            expanded_value = os.path.expandvars(value)
            self.project_env_vars[name] = expanded_value
            if self._find_variables(expanded_value):
                """ se esistono ulteriori variabili nella stringa
                    mettiamole tra le pending """
                pending_vars[name] = expanded_value


        # ------------------------------------------
        # - risoluzione delle pending_vars
        # ------------------------------------------
        resolved: list[str] = []
        n_pending: int = len(pending_vars)
        iterations = 0


        while len(pending_vars) > 0 and iterations < 10:
            iterations += 1
            self.logger.notify(f"iteration number: {iterations}")
            for key, val in pending_vars.items():
                value = self._expand_vars(val, from_last=True)
                if self._find_variables(value):
                    pending_vars[key] = value # replace the value in pending_vars even if it still has unresolved references
                    self.logger.debug(f"Variable {key} still has unresolved references: {value}")
                else:
                    resolved.append(key) # chiave completamente risolta
                    self.logger.info(f"Variable {key} fully resolved: {value}")

                self.project_env_vars[key] = value # replace the value in project_env_vars even if it still has unresolved references

            for key in list(resolved):
                if key in pending_vars:
                    pending_vars.pop(key)

        if len(resolved) != n_pending:
            unresolved_keys = set(pending_vars.keys())
            self.logger.error(f"Circular or unresolved project variables: {', '.join(unresolved_keys)}")
            sys.exit(1)








    # ====================================================
    def _refine_project_vars(self, pending_vars: dict):
        resolved = []
        n_vars: int = len(pending_vars)
        cycles = 0

        while len(pending_vars) > 0 and cycles < 10:
            cycles += 1
            for key, val in pending_vars.items():
                value = self._expand_vars(val, from_last=True)
                if self._find_variables(value):
                    pending_vars[key] = value # replace the value in pending_vars even if it still has unresolved references
                    self.logger.debug(f"Variable {key} still has unresolved references: {value}")
                else:
                    resolved.append(key) # chiave completamente risolta
                    self.logger.info(f"Variable {key} fully resolved: {value}")

                self.project_env_vars[key] = value # replace the value in project_env_vars even if it still has unresolved references

            for key in list(resolved):
                if key in pending_vars:
                    pending_vars.pop(key)


        if len(resolved) != n_vars:
            unresolved_keys = set(pending_vars.keys())
            self.logger.error(f"Circular or unresolved project variables: {', '.join(unresolved_keys)}")
            sys.exit(1)
            # raise ValueError(f"Circular or unresolved project variables: {', '.join(unresolved_keys)}")




    # --------------------------------------------------
    # Bootstrap
    # --------------------------------------------------
    # @timing_logger
    def bootstrap(self, filename: str, bootstrap_main_key: str, log_action: int=0) -> dict[str, str]:
        """
        Legge main_key dal file principale e configura l'engine.
        cone le variabili presenti in questa sezione.
        Non costruisce il resto del documento YAML:
        questo permette di avere tag personalizzati nel documento
        senza doverli interpretare durante il bootstrap.

        Ricerca:
            - projects_env_vars
            - include_keypath_sep
            - top_dir
        """
        if not bootstrap_main_key or not isinstance(bootstrap_main_key, str):
            raise ValueError("bootstrap_main_key must be a non-empty string")

        config_file = self._resolve_file(filename)
        self.logger.info("Bootstrapping YAML engine: %s - bootstrap_main_key: %s", config_file, bootstrap_main_key)
        content = config_file.read_text(encoding="utf-8")
        loader = yaml.SafeLoader(content)

        try:
            root = loader.get_single_node()
            if root is None:
                raise ValueError("Empty main configuration file")

            if not isinstance(root, yaml.MappingNode):
                raise TypeError("Main YAML document must be a mapping")

            bootstrap_data = None
            for key_node, value_node in root.value:
                if ( isinstance(key_node, yaml.ScalarNode) and key_node.value == bootstrap_main_key):
                    bootstrap_data = value_node
                    break

            if bootstrap_data is None:
                bootstrap_node = {}
            else:
                # Costruisce soltanto il nodo bootstrap come dict
                bootstrap_node = loader.construct_object(bootstrap_data, deep=True, )

        finally:
            loader.dispose()

        if not isinstance(bootstrap_node, dict):
            raise TypeError("bootstrap_node must be a YAML mapping")

        # ----------------------------------------------
        # - include_keypath_sep
        # ----------------------------------------------
        include_keypath_sep = bootstrap_node.get("include_keypath_sep", "#")
        if not isinstance(include_keypath_sep, str) or not include_keypath_sep:
            raise ValueError(f"{bootstrap_main_key}.include_keypath_sep must be a non-empty string" )

        self.include_keypath_separator = include_keypath_sep


        # ----------------------------------------------
        # - search_path
        # ----------------------------------------------
        search_paths = bootstrap_node.get("search_path", [])
        if not isinstance(search_paths, list):
            raise TypeError(f"{bootstrap_main_key}.search_path must be a list")

        # inseriamo percorso del file principale
        paths = [config_file.parent]
        # poi quelli che troviamo definiti in config_file
        for item in search_paths:
            if not isinstance(item, str):
                raise TypeError("search_path entries must be strings")

            path = self._expand_path(item)
            if path.is_absolute():
                paths.append(path)
            else:
                paths.append(config_file.parent / path)


        # Combined: conserva i percorsi del costruttore.
        # paths.extend(path for path in self.search_path)
        # self.search_path = self._unique_paths(paths)
        self.main_config_file = config_file
        self._bootstrapped = True
        
        
        self.project_env_vars = bootstrap_node.get("project_env_vars", {})
        if not isinstance(self.project_env_vars, dict):
            raise TypeError(f"{bootstrap_main_key}.project_env_vars must be a mapping") 

        self.logger.info("YAML engine configured:\nseparator%r,\nenv vars:%s",
                            self.include_keypath_separator,
                            # self.search_path,
                            self.project_env_vars,
                            log_it=log_action,
                        )

        return bootstrap_node

    # --------------------------------------------------
    # Keypath
    # --------------------------------------------------
    def _get_keypath(self, data: object, keypath: str) -> object:
        current = data
        for key in keypath.split("."):
            if not isinstance(current, dict):
                raise KeyError( f"Cannot access '{key}' in keypath '{keypath}'" )

            if key not in current:
                raise KeyError( f"Key '{key}' not found in keypath '{keypath}'" )

            current = current[key]

        return current

    # --------------------------------------------------
    # Load
    # --------------------------------------------------
    def load(self, filename_with_pointer: str, *, _parent: Path | None = None, _stack: tuple[Path, ...] = (), ) -> object:
        if not self._bootstrapped:
            raise RuntimeError( "YamlEngine is not bootstrapped. " "Call bootstrap() before load()." )

        target_file, separator, keypath = ( filename_with_pointer.partition(self.include_keypath_separator) )
        keypath = keypath if separator else None
        filename = self._resolve_file(target_file, parent=_parent)

        # Controllo dei cicli nella catena degli include.
        if filename in _stack:
            chain = " -> ".join(str(path) for path in (*_stack, filename))
            raise ValueError(f"Circular YAML include detected: {chain}")

        self.logger.info("Loading YAML file: %s", filename)

        content = filename.read_text(encoding="utf-8")
        content = self._expand_vars(content)

        current_stack = (*_stack, filename)
        loader = lnYamlLoader( content, engine=self, current_file=filename, include_stack=current_stack, )

        try:
            data = loader.get_single_data()
        finally:
            loader.dispose()

        # main_vars appartiene al bootstrap, non ai dati applicativi.
        if filename == self.main_config_file and isinstance(data, dict):
            data.pop("main_vars", None)

        if keypath:
            data = self._get_keypath(data, keypath)

        self.data = data

        return data

    # --------------------------------------------------
    # Export
    # --------------------------------------------------
    def to_yaml( self, title: Path|str|None=None, indent: int=4, sort_keys: bool=False, **kwargs, ) -> str:
        """Converte lo lnDict in una stringa YAML pulita.
            title: se valorizzato viene messo in testa al dict
        """
        data = {title: self.data} if title else self.data
        return yaml.dump( data, indent=indent, sort_keys=sort_keys, default_flow_style=False, **kwargs, )


    def save_yaml( self, filepath, title: str = "", indent: int=4, log_action:int=0, **kwargs, ) -> None:
        """Salva lo lnDict in un file .yaml."""
        yaml_data = self.to_yaml( title=title, indent=indent, **kwargs, )
        now = datetime.now().strftime("%d-%m-%Y_%H:%M")
        comment = f"#{'-' * 20}"
        yaml_data = ( f"{comment}\n" f"#- {now}\n" f"{comment}\n" f"{yaml_data}" )
        Path(filepath).write_text(yaml_data, encoding="utf-8")
        self.logger.notify( "file: [%s] has been written", filepath, stack_trace=False, log_it=log_action)

#################################
# --- Funzione Factory ---
#################################
def get_yamlEngine(logger, search_path: list[str] | None = None, ) -> YamlEngine:
    """
    Crea e restituisce un'istanza di YamlEngine.

    Args:
        search_paths: Lista di percorsi dove cercare i file YAML
        recursive: Se cercare ricorsivamente nelle sottodirectory

    Returns:
        Un'istanza configurata di YamlEngine
    """

    extra_search_paths = [str(Path.cwd()), str(Path(sys.argv[0]).resolve().parent), ]

    paths = list(search_path or [])
    paths.extend(extra_search_paths)
    paths.insert(0, "")

    return YamlEngine( logger=logger, search_path=paths, )













if __name__ == "__main__":
    pyutils_path = Path(__file__).parent.parent / "py_common_utils"
    sys.path.insert(0,str(pyutils_path))
    from print_logger import PrintLogger  # type: ignore[import-not-found]
    config_file_name="yaml_loader_test_file.yaml"

    logger = PrintLogger(name="prova", console_logger_level="info", time_caller_prefix=True)
    C = logger.Colors

    myYaml=get_yamlEngine(logger=logger)
    myYaml.bootstrap(config_file_name, main_key='bootstrap_main_vars')
    conf=myYaml.load(config_file_name)
    myYaml.save_yaml(filepath="yaml_loader_test_file_out.yaml", title="yaml_loader_test_file", indent=4)
