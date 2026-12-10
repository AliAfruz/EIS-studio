import sys

if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--decode-nova":
        from eis_studio.nova_import import write_bundled_nova_result

        write_bundled_nova_result(*sys.argv[2:])
    else:
        from eis_studio.main_window import run

        run()
